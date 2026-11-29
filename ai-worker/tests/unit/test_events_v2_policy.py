import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.config.events_config import load_events_config
from app.events.security_event_engine import EventFrame, SecurityEventEngine
from tests.unit.test_event_risk import observation

ROOT = Path(__file__).resolve().parents[3]


def config_v2(tmp_path, level="HIGH", debounce=0):
    data = json.loads((ROOT / "docs/contracts/examples/events-config-v2.json").read_text("utf8"))
    data["risk"]["levels_by_event_type"]["intrusion"] = level
    data["timing"]["debounce_seconds"] = debounce
    target = tmp_path / "events-v2.json"
    target.write_text(json.dumps(data), "utf8")
    return load_events_config(target)


@pytest.mark.parametrize("level,score", [("LOW", 20), ("MEDIUM", 40), ("HIGH", 70), ("CRITICAL", 90)])
def test_manual_level_is_pinned_for_start_update_end_and_never_increases(tmp_path, level, score):
    config = config_v2(tmp_path, level)
    engine = SecurityEventEngine(config)
    item = observation()
    started = engine.process_frame(EventFrame("camera", 100, (item,)))[0].payload
    # Even an accidental in-memory change must not relabel an existing event.
    config.risk.levels_by_event_type["intrusion"] = "CRITICAL"
    updated = engine.process_frame(EventFrame("camera", 200, (item,)))[0].payload
    ended = engine.process_frame(EventFrame("camera", 202, ()))[0].payload
    for payload in (started, updated, ended):
        assert payload["risk"] == {"score": score, "level": level, "factors": {"base": score, "duration_bonus": 0}}
        assert payload["attributes"]["risk_policy"]["level"] == level
        assert len(payload["attributes"]["risk_policy"]["configuration_checksum"]) == 64
    assert started["event_id"] == updated["event_id"] == ended["event_id"]


def test_region_cooldown_starts_at_accepted_start_and_does_not_stop_other_updates(tmp_path):
    config = config_v2(tmp_path, debounce=1)
    engine = SecurityEventEngine(config)
    first, second = replace(observation(), canonical_track_id="session:1"), replace(observation(), canonical_track_id="session:2")
    assert engine.process_frame(EventFrame("camera", 100, (second, first))) == ()
    starts = engine.process_frame(EventFrame("camera", 101, (second, first)))
    assert [row.payload["canonical_track_id"] for row in starts] == ["session:1"]
    updates = engine.process_frame(EventFrame("camera", 106, (second, first)))
    assert [row.payload["lifecycle"] for row in updates] == ["update"]
    transitions = engine.process_frame(EventFrame("camera", 111, (second, first)))
    assert len([row for row in transitions if row.payload["lifecycle"] == "start"]) == 1
    assert next(row.payload for row in transitions if row.payload["lifecycle"] == "start")["canonical_track_id"] == "session:2"


def test_region_cooldown_can_be_shared_across_engines_and_reset(tmp_path):
    from app.events.security_event_engine import RegionCooldown
    config = config_v2(tmp_path)
    cooldown = RegionCooldown()
    first = SecurityEventEngine(config, region_cooldown=cooldown)
    assert first.process_frame(EventFrame("camera", 100, (observation(),)))
    first.reset()
    second = SecurityEventEngine(config, region_cooldown=cooldown)
    assert not second.process_frame(EventFrame("camera", 105, (replace(observation(), canonical_track_id="new-session:2"),)))
    assert second.process_frame(EventFrame("camera", 110, (replace(observation(), canonical_track_id="new-session:2"),)))
    # Different camera and ROI retain independent start windows.
    assert first.process_frame(EventFrame("other-camera", 105, (observation(),)))


@pytest.mark.parametrize("field,value", [("mode", "formula"), ("levels_by_event_type", {"intrusion": "UNKNOWN"}), ("compatibility_scores", {"HIGH": 10})])
def test_v2_loader_rejects_bad_manual_policy(tmp_path, field, value):
    data = json.loads((ROOT / "docs/contracts/examples/events-config-v2.json").read_text("utf8"))
    data["risk"][field] = value
    target = tmp_path / "bad.json"
    target.write_text(json.dumps(data), "utf8")
    with pytest.raises(ValueError):
        load_events_config(target)


@pytest.mark.parametrize("version,path,value",[
    (2,"timing.end_grace_seconds",-1),(2,"timing.update_interval_seconds",0),(2,"rules.loitering.duration_seconds",0),
    (2,"risk.levels",[]),(2,"risk.levels_by_event_type.intrusion","UNKNOWN"),
    (2,"risk.compatibility_scores.LOW",30),(2,"risk.compatibility_scores.LOW",True),(2,"risk.compatibility_scores.HIGH",71),
    (2,"grouping.window_seconds",0),(2,"grouping.window_seconds",.5),(2,"grouping",{}),(2,"dedup.fields",["camera_id"]),
    (1,"risk.base_scores",{}),(1,"risk.base_scores.intrusion",101),(1,"risk.duration_bonus.points",101),
    (2,"schema_version","9.0.0"),
    (2,"risk.levels",[{"name":"LOW","minimum":0,"maximum":23},{"name":"MEDIUM","minimum":24,"maximum":49},{"name":"HIGH","minimum":50,"maximum":74},{"name":"CRITICAL","minimum":75,"maximum":100}]),
])
def test_bad_configuration_edges_are_rejected(tmp_path,version,path,value):
    source=ROOT / ("docs/contracts/examples/events-config-v2.json" if version==2 else "ai-worker/tests/fixtures/events-v1.json")
    data=json.loads(source.read_text("utf8"));parts=path.split(".");parent=data
    for part in parts[:-1]:parent=parent[part]
    parent[parts[-1]]=value;target=tmp_path/"invalid.json";target.write_text(json.dumps(data),"utf8")
    with pytest.raises(ValueError):load_events_config(target)


def test_missing_invalid_json_and_out_of_range_level(tmp_path):
    with pytest.raises(FileNotFoundError):load_events_config(tmp_path/"missing")
    invalid=tmp_path/"invalid";invalid.write_text("{", "utf8")
    with pytest.raises(ValueError,match="JSON-compatible"):load_events_config(invalid)
    with pytest.raises(ValueError,match="outside"):config_v2(tmp_path).risk.level_for(101)


def test_invalid_roi_dwell_and_active_loitering_condition_change(tmp_path):
    config=config_v2(tmp_path);item=observation()
    invalid=replace(item,zone=replace(item.zone,rule_type="loitering",rule_parameters={"dwell_seconds":-1}))
    with pytest.raises(ValueError,match="positive"):SecurityEventEngine(config).process_frame(EventFrame("camera",100,(invalid,)))
    present=replace(item,zone=replace(item.zone,rule_type="loitering",rule_parameters={"dwell_seconds":1}))
    engine=SecurityEventEngine(config);engine.process_frame(EventFrame("camera",100,(present,)))
    assert engine.process_frame(EventFrame("camera",101,(present,)))
    changed=replace(present,zone=replace(present.zone,rule_parameters={"dwell_seconds":100}))
    assert not engine.process_frame(EventFrame("camera",102,(changed,)))


def test_v2_scope_risk_is_rejected_and_cooldown_owner_survives_file_loop(tmp_path,monkeypatch):
    from threading import Event
    from app import runtime
    from app.runtime_config import camera_configuration,validate_scope_override
    events={"schema_version":"2.0.0","risk":{},"timing":{}}
    with pytest.raises(ValueError):camera_configuration({},events,"camera",[{"scope":"camera","scope_public_id":"camera","config":{"risk":{}}}])
    with pytest.raises(ValueError):validate_scope_override(events,{"scope":"roi","config":{"detector":{}}})
    validate_scope_override(events,{"scope":"roi","config":{"timing":{}}})
    monkeypatch.setenv("SIMULATE_VIDEO_LOOP","1");stop=Event();owners=[]
    def session(*args):
        owners.append(args[-1])
        if len(owners)==2:stop.set()
        return "eof"
    monkeypatch.setattr(runtime,"run_camera",session)
    runtime.process_camera(None,{"source_type":"file"},[],stop,tmp_path)
    assert len(owners)==2 and owners[0] is owners[1]


def test_fleet_passes_one_process_cooldown_owner_across_camera_jobs(tmp_path,monkeypatch):
    from threading import Event
    from app import runtime
    stop=Event();owners=[]
    class Redis:
        def __enter__(self):return self
        def __exit__(self,*_):pass
        def get(self,*_):return '{"cameras":[],"overrides":[]}'
    class Fleet:
        def __init__(self,process):self.process=process
        def reconcile(self,_):
            self.process({},[],Event());self.process({},[],Event());stop.set()
        def close(self):pass
    monkeypatch.setattr(runtime,"Event",lambda:stop)
    monkeypatch.setattr(runtime.signal,"signal",lambda *_:None)
    monkeypatch.setattr(runtime.Redis,"from_url",lambda *_,**__:Redis())
    monkeypatch.setattr(runtime,"CameraFleet",Fleet)
    monkeypatch.setattr(runtime,"process_camera",lambda *args:owners.append(args[-1]))
    for key,value in {"REDIS_HOST":"127.0.0.1","REDIS_PORT":"56379","REDIS_DATABASE":"12","WORKER_CONFIG_KEY":"test","HEARTBEAT_PATH":str(tmp_path/"heartbeat")}.items():monkeypatch.setenv(key,value)
    runtime.run()
    assert len(owners)==2 and owners[0] is owners[1]


def test_runtime_merge_rejects_unknown_fields():
    from app.runtime_config import merge_config
    with pytest.raises(ValueError):merge_config({"timing":{}},{"unknown":{}})


@pytest.mark.parametrize("uri",["http://camera/live","rtsp:///live","rtsp://user:password@camera/live"])
def test_runtime_rejects_unsafe_rtsp_source(tmp_path,uri):
    from app.runtime_config import resolve_source
    with pytest.raises(ValueError):resolve_source({"source_type":"rtsp","source_uri":uri,"secret_ref":None},tmp_path,{})
