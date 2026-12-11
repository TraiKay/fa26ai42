import pytest
from sqlalchemy import select

from fa26ai42_backend.config_conversion import plan_conversion, apply_conversion
from fa26ai42_backend.configuration import config_checksum
from fa26ai42_backend.models import Camera, ConfigRevision, User


def test_conversion_dry_run_preserves_history_and_other_fields_then_applies_exact_plan(session_factory):
    with session_factory.begin() as session:
        admin=User(username="convert-admin",password_hash="unused",role="admin",is_active=True)
        camera=Camera(name="Test",source_type="file",source_uri="sample.mp4")
        session.add_all([admin,camera]);session.flush();actor_id=admin.id
        for scope,target,config in (("global",None,{"timing":{"debounce_seconds":2},"risk":{"base_scores":{"intrusion":30}}}),
                                    ("camera",camera.public_id,{"risk":{"base_scores":{"intrusion":90}},"detector":{"confidence_threshold":.4}})):
            session.add(ConfigRevision(scope=scope,scope_public_id=target,revision=1,config_version="1.1.0",config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=admin.id))
    with session_factory() as session:
        plan=plan_conversion(session)
        assert not plan["blockers"] and len(plan["items"]) == 2
        assert plan["items"][0]["config"]["timing"] == {"debounce_seconds":2}
        assert plan["items"][0]["config"]["risk"]["levels_by_event_type"]["intrusion"] == "HIGH"
        assert "risk" not in plan["items"][1]["config"]
        assert all(row.revision == 1 and row.is_active for row in session.scalars(select(ConfigRevision)))
    with session_factory.begin() as session:
        assert apply_conversion(session,actor_id,plan["plan_checksum"]) == 2
    with session_factory() as session:
        rows=session.scalars(select(ConfigRevision).order_by(ConfigRevision.id)).all()
        assert len(rows)==4 and not rows[0].is_active and not rows[1].is_active
        assert rows[0].config["risk"]["base_scores"]["intrusion"] == 30
        assert all(row.config_version=="2.0.0" for row in rows[2:])
        assert plan_conversion(session)["items"] == []
    with session_factory.begin() as session:
        with pytest.raises(ValueError,match="plan"):
            apply_conversion(session,actor_id,plan["plan_checksum"])


def test_conversion_blocks_unknown_legacy_fields_and_invalid_actor(session_factory):
    with session_factory.begin() as session:
        user=User(username="guard",password_hash="unused",role="user",is_active=True);session.add(user);session.flush();actor_id=user.id
        config={"video":{"fps":12}}
        session.add(ConfigRevision(scope="global",scope_public_id=None,revision=1,config_version="1.0.0",config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=user.id))
    with session_factory.begin() as session:
        plan=plan_conversion(session);assert plan["blockers"]
        with pytest.raises(ValueError,match="admin"):
            apply_conversion(session,actor_id,plan["plan_checksum"])
    with session_factory.begin() as session:
        admin=User(username="active-admin",password_hash="unused",role="admin",is_active=True);session.add(admin);session.flush()
        with pytest.raises(ValueError,match="blockers"):apply_conversion(session,admin.id,plan["plan_checksum"])


def test_conversion_merged_scope_failure_rolls_back_all_revisions(session_factory):
    with session_factory.begin() as session:
        admin=User(username="admin",password_hash="unused",role="admin",is_active=True);camera=Camera(name="Test",source_type="file",source_uri="sample.mp4")
        session.add_all([admin,camera]);session.flush();actor_id=admin.id
        for scope,target,config in (("global",None,{"tracker":{"track_high_threshold":.2}}),("camera",camera.public_id,{"tracker":{"track_low_threshold":.3}})):
            session.add(ConfigRevision(scope=scope,scope_public_id=target,revision=1,config_version="1.1.0",config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=admin.id))
    with session_factory() as session:plan=plan_conversion(session);assert not plan["blockers"]
    with pytest.raises(ValueError,match="conflict"):
        with session_factory.begin() as session:apply_conversion(session,actor_id,plan["plan_checksum"])
    with session_factory() as session:assert all(row.revision==1 and row.is_active for row in session.scalars(select(ConfigRevision)))


def test_empty_plan_and_scoped_risk_only_tombstone_are_supported(session_factory):
    with session_factory.begin() as session:
        admin=User(username="admin",password_hash="unused",role="admin",is_active=True);session.add(admin);session.flush();actor_id=admin.id
        plan=plan_conversion(session);assert apply_conversion(session,actor_id,plan["plan_checksum"])==0
    with session_factory.begin() as session:
        camera=Camera(name="Test",source_type="file",source_uri="sample.mp4");session.add(camera);session.flush()
        config={"risk":{"base_scores":{"intrusion":90}}}
        session.add(ConfigRevision(scope="camera",scope_public_id=camera.public_id,revision=1,config_version="1.0.0",config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=actor_id))
    with session_factory.begin() as session:
        plan=plan_conversion(session);assert apply_conversion(session,actor_id,plan["plan_checksum"])==1
        active=session.scalar(select(ConfigRevision).where(ConfigRevision.is_active));assert active.config=={}
