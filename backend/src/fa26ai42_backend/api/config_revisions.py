import hashlib
import json

from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select, update, text
from sqlalchemy.exc import IntegrityError

from fa26ai42_backend.api.dependencies import AdminUser, DatabaseSession
from fa26ai42_backend.models import Camera, ConfigRevision, Roi, User
from fa26ai42_backend.schemas import ConfigRevisionCreate, ConfigRevisionResponse, ConfigEffectiveResponse
from fa26ai42_backend.configuration import effective_config, config_checksum, validate_active_scopes
from fa26ai42_backend.behavior_configuration import active_behavior_overrides, effective_behaviors, validate_behavior_targets
from fa26ai42_backend.detection_configuration import detection_defaults, status_settings, validate_detection_fragment


router = APIRouter(prefix="/config-revisions", tags=["Cấu hình runtime"])


@router.get("/effective", response_model=ConfigEffectiveResponse)
def get_effective_config(session: DatabaseSession, admin: AdminUser, scope: Literal["global"] = "global") -> ConfigEffectiveResponse:
    del admin, scope
    active = session.scalar(select(ConfigRevision).where(ConfigRevision.scope == "global", ConfigRevision.is_active.is_(True)))
    override = {key: value for key, value in active.config.items() if key not in ("behaviors", "detection")} if active else {}
    try:
        effective = effective_config([override])
    except ValueError:
        raise HTTPException(status_code=409, detail="Cấu hình cũ cần chuyển đổi. Chạy công cụ dry-run trước khi áp dụng cấu hình hiện hành.") from None
    version = active.config_version if active and active.config_version == "3.1.0" else effective["schema_version"]
    if version == "3.1.0":
        effective = {**effective, "detection": {**detection_defaults(), "status": status_settings(active.config if active else None)}}
        if active and "detection" in active.config:
            override = {**override, "detection": active.config["detection"]}
    return ConfigEffectiveResponse(current_revision=active.revision if active else 0, config_version=version, active_override=override,
        effective_config=effective, checksum=config_checksum(effective))


@router.get("/behaviors")
def get_behaviors(session: DatabaseSession, admin: AdminUser, scope: Literal["global", "camera", "roi"],
                  scope_public_id: UUID | None = None):
    target = ConfigRevisionCreate(scope=scope, scope_public_id=scope_public_id, config_version="2.1.0",
                                  expected_revision=0, config={"behaviors": {}}) if (scope == "global") == (scope_public_id is None) else None
    if target is None:
        raise HTTPException(422, "Cần chọn phạm vi hợp lệ")
    validate_scope_target(target, session)
    active = active_behavior_overrides(session)
    own = active.get((scope, scope_public_id), {})
    effective = effective_behaviors([active.get(("global", None), {}), own])
    if scope == "roi":
        effective["near_moto"]["enabled"] = own.get("near_moto", {}).get("enabled") is True
    latest_row = session.scalar(select(ConfigRevision).where(
        ConfigRevision.scope == scope, ConfigRevision.scope_public_id == scope_public_id
    ).order_by(ConfigRevision.revision.desc()).limit(1))
    revision = latest_row.revision if latest_row else 0
    return {
        "current_revision": revision,
        "config_version": latest_row.config_version if latest_row else "3.0.0",
        "effective_config": effective,
    }


def checksum_config(config: dict[str, object]) -> str:
    canonical = json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def response_for(revision: ConfigRevision, creator: User) -> ConfigRevisionResponse:
    return ConfigRevisionResponse(
        scope=revision.scope,
        scope_public_id=revision.scope_public_id,
        revision=revision.revision,
        config_version=revision.config_version,
        config=revision.config,
        checksum=revision.checksum,
        is_active=revision.is_active,
        created_by_user_public_id=creator.public_id,
        created_at=revision.created_at,
    )


def validate_scope_target(body: ConfigRevisionCreate, session: DatabaseSession) -> None:
    if body.scope == "camera":
        exists = session.scalar(
            select(Camera.id).where(
                Camera.public_id == body.scope_public_id,
                Camera.deleted_at.is_(None),
            )
        )
    elif body.scope == "roi":
        exists = session.scalar(
            select(Roi.id).where(Roi.public_id == body.scope_public_id, Roi.deleted_at.is_(None))
        )
    else:
        return
    if exists is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy scope target")


@router.get("", response_model=list[ConfigRevisionResponse])
def list_revisions(
    session: DatabaseSession,
    admin: AdminUser,
) -> list[ConfigRevisionResponse]:
    del admin
    rows = session.execute(
        select(ConfigRevision, User)
        .join(User, User.id == ConfigRevision.created_by_user_id)
        # Revision creation order remains stable when the wall clock is adjusted.
        .order_by(ConfigRevision.id.desc())
        .limit(500)
    )
    return [response_for(revision, creator) for revision, creator in rows]


@router.post("", response_model=ConfigRevisionResponse, status_code=status.HTTP_201_CREATED)
def create_revision(
    body: ConfigRevisionCreate,
    session: DatabaseSession,
    admin: AdminUser,
) -> ConfigRevisionResponse:
    validate_scope_target(body, session)
    # Serialize all scopes, including first writes that have no row to lock yet.
    session.execute(text("SELECT pg_advisory_xact_lock(:key)").bindparams(key=int.from_bytes(hashlib.sha256(b"config-revisions").digest()[:8], "big", signed=True)))
    target_match = ConfigRevision.scope == body.scope
    if body.scope_public_id is None:
        target_match = target_match & ConfigRevision.scope_public_id.is_(None)
    else:
        target_match = target_match & (ConfigRevision.scope_public_id == body.scope_public_id)
    latest = session.scalar(
        select(ConfigRevision)
        .where(target_match)
        .order_by(ConfigRevision.revision.desc())
        .limit(1)
        .with_for_update()
    )
    configuration = body.config
    version = body.config_version
    if latest is not None and latest.config_version == "3.1.0" and version != "3.1.0":
        raise HTTPException(status_code=409, detail="Scope đã dùng config 3.1.0; cần client mới để giữ cấu hình hiện có.")
    if latest is not None and latest.config_version == "3.0.0" and version not in ("3.0.0", "3.1.0"):
        raise HTTPException(status_code=409, detail="Scope đã dùng config 3.0.0; cần client mới để giữ cấu hình hiện có.")
    if version in ("2.0.0", "2.1.0", "3.0.0", "3.1.0"):
        if body.expected_revision != (latest.revision if latest else 0):
            raise HTTPException(status_code=409, detail="Có revision mới. Hãy tải lại cấu hình.")
        global_revision = session.scalar(select(ConfigRevision).where(ConfigRevision.scope == "global", ConfigRevision.is_active.is_(True)))
        ancestors = [global_revision.config] if global_revision and body.scope != "global" else []
        if body.scope == "roi":
            camera_id = session.scalar(select(Camera.public_id).join(Roi, Roi.camera_id == Camera.id).where(Roi.public_id == body.scope_public_id))
            camera_revision = session.scalar(select(ConfigRevision).where(ConfigRevision.scope == "camera", ConfigRevision.scope_public_id == camera_id, ConfigRevision.is_active.is_(True)))
            if camera_revision:
                ancestors.append(camera_revision.config)
        try:
            previous = latest.config if latest and latest.is_active else {}
            if version in ("2.1.0", "3.0.0", "3.1.0"):
                # Merge the proposed change against current effective shape, then retain only local patch keys.
                def patch(old, changes):
                    old = old if isinstance(old, dict) else {}
                    return {**old, **{key: patch(old.get(key, {}), value) if isinstance(value, dict) else value
                                      for key, value in changes.items()}}
                changes = {**body.config, "behaviors": body.config.get("behaviors", {})} if version == "2.1.0" else body.config
                configuration = patch(previous, changes)
                if "behaviors" in configuration:
                    validate_behavior_targets(session, body.scope, body.scope_public_id, configuration["behaviors"])
                if "detection" in configuration:
                    validate_detection_fragment(
                        configuration["detection"], body.scope, session=session, camera_public_id=body.scope_public_id
                    )
            elif "behaviors" in previous:
                configuration = {**body.config, "behaviors": previous["behaviors"]}
                version = "2.1.0"
            effective_config([*ancestors, configuration])
            validate_active_scopes(session, body.scope, body.scope_public_id, configuration)
        except ValueError:
            raise HTTPException(status_code=422, detail="Bản ghi đè không tạo được cấu hình hiệu lực hợp lệ. Kiểm tra hoặc chuyển đổi revision cũ.") from None
    elif latest is not None and latest.config_version in ("2.0.0", "2.1.0", "3.0.0", "3.1.0"):
        raise HTTPException(status_code=409, detail="Scope đã dùng config 2.0.0; không được ghi đè bằng client cũ.")
    session.execute(
        update(ConfigRevision)
        .where(target_match, ConfigRevision.is_active.is_(True))
        .values(is_active=False)
    )
    revision = ConfigRevision(
        scope=body.scope,
        scope_public_id=body.scope_public_id,
        revision=1 if latest is None else latest.revision + 1,
        config_version=version,
        config=configuration,
        checksum=checksum_config(configuration),
        is_active=True,
        created_by_user_id=admin.id,
    )
    session.add(revision)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Xung đột revision cấu hình") from None
    session.refresh(revision)
    return response_for(revision, admin)
