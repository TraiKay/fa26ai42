"""Offline deterministic policy/cooldown smoke, without a model or network."""
import argparse
import json
from dataclasses import replace

from app.config.events_config import load_events_config
from app.events.security_event_engine import EventFrame,EventObservation,SecurityEventEngine,RegionCooldown
from app.zones.zone_manager import Zone


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--config",required=True);args=parser.parse_args()
    config=load_events_config(args.config)
    assert config.schema_version=="2.0.0" and set(config.risk.levels_by_event_type.values())=={"HIGH"}
    config=replace(config,timing=replace(config.timing,debounce_seconds=0))
    zone=Zone(zone_id="synthetic-roi",name="Vùng test",rule_type="intrusion",polygon=((0,0),(100,0),(0,100)),groups_watched=frozenset({"people"}))
    first=EventObservation(zone,"synthetic-session:1",3,"person","people",.95,(10,10,30,60),(20,60),"person")
    second=replace(first,canonical_track_id="synthetic-session:2")
    cache=RegionCooldown();engine=SecurityEventEngine(config,region_cooldown=cache)
    start=engine.process_frame(EventFrame("synthetic-camera",1000,(second,first)))
    assert len(start)==1 and start[0].payload["canonical_track_id"]==first.canonical_track_id
    transitions=engine.process_frame(EventFrame("synthetic-camera",1010,(second,first)))
    assert len([row for row in transitions if row.payload["lifecycle"]=="start"])==1
    engine.reset();engine=SecurityEventEngine(config,region_cooldown=cache)
    assert not engine.process_frame(EventFrame("synthetic-camera",1015,(first,)))
    assert engine.process_frame(EventFrame("synthetic-camera",1020,(first,)))
    update=engine.process_frame(EventFrame("synthetic-camera",1080,(first,)))[0].payload
    assert update["risk"]["score"]==70 and update["risk"]["level"]=="HIGH" and update["risk"]["factors"]["duration_bonus"]==0
    assert len(update["attributes"]["risk_policy"]["configuration_checksum"])==64
    print(json.dumps({"policy":"2.0.0","default":"HIGH","score":70,"duration_bonus":0,"region_cooldown_across_reset":True,"synthetic":True}))


if __name__=="__main__":main()
