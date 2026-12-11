from copy import deepcopy

import pytest
from sqlalchemy import select

from fa26ai42_backend.configuration import config_checksum
from fa26ai42_backend.models import Camera, ConfigRevision, User


def seed(factory, *, version='2.1.0', configuration=None):
    with factory.begin() as session:
        actor = User(username='convert3', password_hash='unused', role='admin', is_active=True)
        camera = Camera(name='CAM 01 test', source_type='file', source_uri='sample.mp4')
        session.add_all([actor, camera])
        session.flush()
        config = configuration or {'timing': {'debounce_seconds':0.5, 'cooldown_seconds':10,
                    'cooldown_scope':'camera_roi_event_type'},
                    'behaviors': {'presence': {'threshold_seconds':5}, 'gathering': {'threshold_seconds':5}}}
        session.add(ConfigRevision(scope='camera', scope_public_id=camera.public_id, revision=7,
                    config_version=version, config=deepcopy(config), checksum=config_checksum(config),
                    is_active=True, created_by_user_id=actor.id))
        return actor.id, config


def test_v3_dry_run_preserves_thresholds_behaviors_and_historical_revision(session_factory):
    from fa26ai42_backend.config_conversion_v3 import plan_conversion, apply_conversion
    actor, config = seed(session_factory)
    with session_factory() as session:
        plan = plan_conversion(session)
        assert not plan['blockers'] and len(plan['items']) == 1
        updated = plan['items'][0]['config']
        assert updated['timing'] == {**config['timing'], 'cooldown_scope':'camera_session_roi_event_type_track'}
        assert updated['behaviors'] == config['behaviors']
        assert session.scalar(select(ConfigRevision)).config == config
    with session_factory.begin() as session:
        assert apply_conversion(session, actor, plan['plan_checksum']) == 1
    with session_factory() as session:
        old, new = session.scalars(select(ConfigRevision).order_by(ConfigRevision.id)).all()
        assert old.revision == 7 and old.config == config and old.config_version == '2.1.0' and not old.is_active
        assert new.revision == 8 and new.is_active and new.config_version == '3.0.0'
        assert new.config == updated
        assert plan_conversion(session)['items'] == []
    with session_factory.begin() as session:
        with pytest.raises(ValueError, match='changed'):
            apply_conversion(session, actor, plan['plan_checksum'])


@pytest.mark.parametrize('configuration', [{'unknown':True}, {'timing': {'debounce_seconds':-1}},
                                        {'behaviors': {'presence': {'threshold_seconds':-5}}}])
def test_v3_conversion_blocks_invalid_override_without_dropping_it(session_factory, configuration):
    from fa26ai42_backend.config_conversion_v3 import plan_conversion, apply_conversion
    actor, config = seed(session_factory, configuration=configuration)
    with session_factory.begin() as session:
        plan = plan_conversion(session)
        assert plan['blockers']
        with pytest.raises(ValueError, match='blockers'):
            apply_conversion(session, actor, plan['plan_checksum'])
        assert session.scalar(select(ConfigRevision)).config == config


def test_v3_conversion_rejects_legacy_formula_and_non_admin(session_factory):
    from fa26ai42_backend.config_conversion_v3 import plan_conversion, apply_conversion
    actor, _ = seed(session_factory, version='1.1.0', configuration={'risk':{'base_scores':{'intrusion':70}}})
    with session_factory.begin() as session:
        plan = plan_conversion(session)
        assert plan['blockers']
        with pytest.raises(ValueError, match='admin'):
            apply_conversion(session, -1, plan['plan_checksum'])


def test_old_v2_converter_never_downgrades_v3_or_behavior_revision(session_factory):
    from fa26ai42_backend.config_conversion import plan_conversion
    seed(session_factory, version='3.0.0', configuration={'timing':{'debounce_seconds':0.5}})
    with session_factory() as session:
        assert plan_conversion(session)['items'] == []


def test_v3_plan_detects_changes_in_an_already_v3_ancestor(session_factory):
    from fa26ai42_backend.config_conversion_v3 import plan_conversion, apply_conversion
    actor, _ = seed(session_factory)
    with session_factory.begin() as session:
        config = {'timing':{'debounce_seconds':1}}
        session.add(ConfigRevision(scope='global',scope_public_id=None,revision=1,config_version='3.0.0',
                    config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=actor))
    with session_factory() as session:
        plan = plan_conversion(session)
    with session_factory.begin() as session:
        ancestor = session.scalar(select(ConfigRevision).where(ConfigRevision.scope=='global'))
        ancestor.config = {'timing':{'debounce_seconds':2}}
        ancestor.checksum = config_checksum(ancestor.config)
    with session_factory.begin() as session:
        with pytest.raises(ValueError,match='changed'):
            apply_conversion(session,actor,plan['plan_checksum'])
        assert session.scalar(select(ConfigRevision).where(ConfigRevision.scope=='camera')).is_active


def test_v3_combined_validation_rolls_back_even_if_caller_catches_error(session_factory):
    from fa26ai42_backend.config_conversion_v3 import plan_conversion, apply_conversion
    actor, _ = seed(session_factory, configuration={'tracker':{'track_low_threshold':0.2}})
    with session_factory.begin() as session:
        config = {'tracker':{'track_high_threshold':0.15}}
        session.add(ConfigRevision(scope='global',scope_public_id=None,revision=1,config_version='3.0.0',
                    config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=actor))
    with session_factory.begin() as session:
        plan = plan_conversion(session)
        assert not plan['blockers']
        with pytest.raises(ValueError,match='conflict'):
            apply_conversion(session,actor,plan['plan_checksum'])
        # The outer transaction intentionally commits after catching the error.
    with session_factory() as session:
        rows = session.scalars(select(ConfigRevision).order_by(ConfigRevision.id)).all()
        assert len(rows)==2 and all(row.is_active for row in rows)
        assert rows[0].config_version=='2.1.0' and rows[0].revision==7


def test_v3_conversion_validates_behaviors_against_ancestors(session_factory):
    from fa26ai42_backend.config_conversion_v3 import plan_conversion, apply_conversion
    actor, _ = seed(session_factory, configuration={'behaviors':{'timing':{'max_observation_gap_seconds':5}}})
    with session_factory.begin() as session:
        config = {'behaviors':{'timing':{'missing_grace_seconds':10}}}
        session.add(ConfigRevision(scope='global',scope_public_id=None,revision=1,config_version='3.0.0',
                    config=config,checksum=config_checksum(config),is_active=True,created_by_user_id=actor))
    with session_factory.begin() as session:
        plan = plan_conversion(session)
        assert not plan['blockers']
        assert apply_conversion(session,actor,plan['plan_checksum'])==1


def test_empty_v3_conversion_and_no_behavior_fragment_are_valid(session_factory):
    from fa26ai42_backend.config_conversion_v3 import plan_conversion, apply_conversion
    actor, _ = seed(session_factory, configuration={'timing':{'debounce_seconds':0.5}})
    with session_factory.begin() as session:
        plan = plan_conversion(session)
        assert apply_conversion(session,actor,plan['plan_checksum'])==1
    with session_factory.begin() as session:
        plan = plan_conversion(session)
        assert not plan['items']
        assert apply_conversion(session,actor,plan['plan_checksum'])==0
