import json

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from fa26ai42_backend.models import Camera, ConfigRevision, Roi


def build_runtime_snapshot(session: Session) -> dict:
    cameras = session.scalars(
        select(Camera).where(Camera.enabled, Camera.deleted_at.is_(None)).order_by(Camera.id)
    ).all()
    result = []
    for camera in cameras:
        rois = session.scalars(select(Roi).where(
            Roi.camera_id == camera.id, Roi.enabled, Roi.deleted_at.is_(None)
        ).order_by(Roi.id))
        result.append({
            "public_id": str(camera.public_id),
            "name": camera.name,
            "source_type": camera.source_type,
            "source_uri": camera.source_uri,
            "secret_ref": camera.secret_ref,
            "rois": [{
                "public_id": str(roi.public_id),
                "name": roi.name,
                "rule_type": roi.rule_type,
                "system_rule": roi.system_rule,
                "polygon": roi.polygon,
                "coordinate_space": roi.coordinate_space,
                "groups_watched": roi.groups_watched,
                "groups_forbidden": roi.groups_forbidden,
                "rule_parameters": roi.rule_parameters,
                "enabled": roi.enabled,
            } for roi in rois],
        })
    revisions = session.scalars(select(ConfigRevision).where(ConfigRevision.is_active).order_by(ConfigRevision.id))
    return {
        "cameras": result,
        "overrides": [{
            "scope": revision.scope,
            "scope_public_id": str(revision.scope_public_id) if revision.scope_public_id is not None else None,
            "revision": revision.revision,
            "config_version": revision.config_version,
            "config": revision.config,
        } for revision in revisions],
    }


def publish_runtime_snapshot(session: Session, redis: Redis, key: str, *, ttl_seconds: int) -> None:
    redis.set(key, json.dumps(build_runtime_snapshot(session), sort_keys=True, ensure_ascii=False), ex=ttl_seconds)
