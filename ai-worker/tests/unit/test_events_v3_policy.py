import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from app.config.events_config import load_events_config
from app.events.security_event_engine import EventFrame, RegionCooldown, SecurityEventEngine
from app.runtime_config import camera_configuration, validate_scope_override
from tests.unit.test_event_risk import observation

ROOT = Path(__file__).resolve().parents[3]
SESSION = '11111111-1111-4111-8111-111111111111'
OTHER_SESSION = '22222222-2222-4222-8222-222222222222'


def config_v3(tmp_path, *, debounce=0):
    data = json.loads((ROOT/'docs/contracts/examples/events-config-v3.json').read_text(encoding='utf-8'))
    data['timing']['debounce_seconds'] = debounce
    target = tmp_path/'events-v3.json'
    target.write_text(json.dumps(data), encoding='utf-8')
    return load_events_config(target)


def tracked(number=1, *, session=SESSION, kind='intrusion', roi=None):
    item = observation()
    zone = replace(item.zone, rule_type=kind,
                   groups_watched=frozenset() if kind == 'restricted' else frozenset({'people'}),
                   groups_forbidden=frozenset({'people'}) if kind == 'restricted' else frozenset(),
                   rule_parameters={'dwell_seconds':1} if kind == 'loitering' else {})
    if roi:
        zone = replace(zone, zone_id=roi)
    return replace(item, zone=zone, canonical_track_id=f'{session}:{number}')


@pytest.mark.parametrize('kind', ['intrusion','restricted','loitering'])
def test_two_tracks_in_same_frame_have_independent_confirmed_events(tmp_path, kind):
    engine = SecurityEventEngine(config_v3(tmp_path, debounce=1))
    first, second = tracked(kind=kind), tracked(2, kind=kind)
    assert not engine.process_frame(EventFrame('camera',100,(first,second)))
    if kind == 'loitering':
        assert not engine.process_frame(EventFrame('camera',101,(first,second)))
        at = 102
    else:
        at = 101
    starts = engine.process_frame(EventFrame('camera',at,(first,second)))
    assert len(starts) == 2
    assert {row.payload['canonical_track_id'] for row in starts} == {first.canonical_track_id,second.canonical_track_id}
    assert len({row.payload['event_id'] for row in starts}) == 2
    for row in starts:
        assert row.payload['schema_version'] == '1.0.0'
        assert row.payload['dedup_key'] == ':'.join(['camera', first.zone.zone_id, kind, row.payload['canonical_track_id']])


def test_second_person_two_seconds_later_is_not_suppressed(tmp_path):
    engine = SecurityEventEngine(config_v3(tmp_path,debounce=1))
    first, second = tracked(), tracked(2)
    engine.process_frame(EventFrame('camera',100,(first,)))
    original = engine.process_frame(EventFrame('camera',101,(first,)))[0].payload
    assert not engine.process_frame(EventFrame('camera',102,(first,second)))
    newer = engine.process_frame(EventFrame('camera',103,(first,second)))
    assert len(newer) == 1 and newer[0].payload['canonical_track_id'] == second.canonical_track_id
    assert newer[0].payload['event_id'] != original['event_id']


def test_cooldown_starts_at_start_and_not_at_end(tmp_path):
    engine = SecurityEventEngine(config_v3(tmp_path))
    item = tracked()
    first = engine.process_frame(EventFrame('camera',100,(item,)))[0].payload
    end = engine.process_frame(EventFrame('camera',102,()))[0].payload
    assert not engine.process_frame(EventFrame('camera',109,(item,)))
    assert not engine.process_frame(EventFrame('camera',109.99,(item,)))
    second = engine.process_frame(EventFrame('camera',110,(item,)))[0].payload
    assert first['event_id'] == end['event_id'] != second['event_id']


def test_same_track_start_update_end_stays_one_id_and_risk(tmp_path):
    engine = SecurityEventEngine(config_v3(tmp_path))
    item = tracked()
    start = engine.process_frame(EventFrame('camera',100,(item,)))[0].payload
    assert not engine.process_frame(EventFrame('camera',101,(item,)))
    update = engine.process_frame(EventFrame('camera',130,(item,)))[0].payload
    end = engine.process_frame(EventFrame('camera',132,()))[0].payload
    assert start['event_id'] == update['event_id'] == end['event_id']
    assert [row['lifecycle'] for row in (start,update,end)] == ['start','update','end']
    assert all(row['risk']['level'] == 'HIGH' and row['risk']['score'] == 70 for row in (start,update,end))


@pytest.mark.parametrize('scope', ['camera','roi','event_type','session'])
def test_scope_changes_do_not_share_track_cooldown(tmp_path, scope):
    config = config_v3(tmp_path)
    owner = RegionCooldown()
    first = SecurityEventEngine(config,region_cooldown=owner)
    assert first.process_frame(EventFrame('camera',100,(tracked(),)))
    item, camera = tracked(), 'camera'
    if scope == 'camera':
        camera = 'other-camera'
    elif scope == 'roi':
        item = tracked(roi='other-roi')
    elif scope == 'event_type':
        item = tracked(kind='restricted')
    else:
        item = tracked(session=OTHER_SESSION)
    second = SecurityEventEngine(config,region_cooldown=owner)
    assert second.process_frame(EventFrame(camera,101,(item,)))


def test_shared_owner_blocks_same_track_after_engine_reset_until_expiry(tmp_path):
    config, owner = config_v3(tmp_path), RegionCooldown()
    first = SecurityEventEngine(config,region_cooldown=owner)
    assert first.process_frame(EventFrame('camera',100,(tracked(),)))
    first.reset()
    replacement = SecurityEventEngine(config,region_cooldown=owner)
    assert not replacement.process_frame(EventFrame('camera',105,(tracked(),)))
    assert replacement.process_frame(EventFrame('camera',110,(tracked(),)))


def test_expired_entries_are_pruned_on_frames_even_without_new_start(tmp_path):
    config, owner = config_v3(tmp_path), RegionCooldown()
    engine = SecurityEventEngine(config,region_cooldown=owner)
    assert len(engine.process_frame(EventFrame('camera',100,tuple(tracked(i) for i in range(1,101))))) == 100
    assert len(owner._until) == 100
    engine.process_frame(EventFrame('camera',111,()))
    assert not owner._until


def test_another_camera_clock_cannot_prune_still_valid_camera_window(tmp_path):
    config, owner = config_v3(tmp_path), RegionCooldown()
    first = SecurityEventEngine(config,region_cooldown=owner)
    first.process_frame(EventFrame('camera',100,(tracked(),)))
    other = SecurityEventEngine(config,region_cooldown=owner)
    other.process_frame(EventFrame('other-camera',1000,(tracked(),)))
    replacement = SecurityEventEngine(config,region_cooldown=owner)
    assert not replacement.process_frame(EventFrame('camera',105,(tracked(),)))
    assert len(owner._until) == 2


def test_shared_owner_atomically_accepts_same_key_once():
    owner = RegionCooldown()
    key = ('camera','roi','intrusion',f'{SESSION}:1')
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _:owner.accept(key,100,10),range(32)))
    assert sum(results) == 1


@pytest.mark.parametrize('value', ['camera_roi_event_type','canonical_track','invalid'])
def test_loader_rejects_wrong_scope_for_v3(tmp_path,value):
    data = json.loads((ROOT/'docs/contracts/examples/events-config-v3.json').read_text(encoding='utf-8'))
    data['timing']['cooldown_scope'] = value
    target = tmp_path/'invalid.json'
    target.write_text(json.dumps(data),encoding='utf-8')
    with pytest.raises(ValueError,match='cooldown'):
        load_events_config(target)


def test_runtime_v3_keeps_scope_guard_and_exact_override_values():
    events = {'schema_version':'3.0.0','timing':{'debounce_seconds':1,'cooldown_seconds':10}}
    valid = {'scope':'camera','scope_public_id':'camera','config':{'timing':{'debounce_seconds':0.5,'cooldown_seconds':0}}}
    _, effective = camera_configuration({},events,'camera',[valid])
    assert effective['timing'] == {'debounce_seconds':0.5,'cooldown_seconds':0}
    assert events['timing']['cooldown_seconds'] == 10
    for scoped in ({'scope':'camera','config':{'risk':{}}},
                   {'scope':'roi','config':{'grouping':{}}},
                   {'scope':'roi','config':{'detector':{}}}):
        with pytest.raises(ValueError):
            validate_scope_override(events,scoped)
