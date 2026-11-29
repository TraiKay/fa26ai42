"""Process enabled cameras with private trackers and shared model weights."""

import json
import hashlib
import os
import signal
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock, Thread
from weakref import WeakValueDictionary
from urllib.parse import quote
from uuid import UUID, uuid4

from redis import Redis

from app.camera_fleet import CameraFleet
from app.config.ai_config import load_ai_config, resolve_device
from app.config.behavior_config import camera_behavior_config, gathering_settings, presence_settings, roi_near_moto_settings
from app.config.events_config import load_events_config
from app.events.behavior_output import BehaviorOutput
from app.events.gathering import Gathering, GatheringFrame
from app.events.long_presence import LongPresence, PresenceFrame
from app.events.person_near_moto import NearMotoFrame, PersonNearMoto
from app.events.pipeline_adapter import event_frame_from_pipeline
from app.events.security_event_engine import EventFrame, SecurityEventEngine, RegionCooldown
from app.live.live_frame_publisher import LiveFramePublisher, LiveFramePublisherConfig
from app.media.evidence_manager import EvidenceManager
from app.runtime_config import camera_configuration, camera_zones, merge_config, resolve_source, validate_scope_override
from app.video.source import MP4Replay, MP4VideoSource, RTSPVideoSource


def config_file(directory: Path, name: str, data: dict) -> Path:
    path = directory / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class SharedModel:
    def __init__(self, path):
        from app.detection.model_loader import load_yolo_model
        self.model = load_yolo_model(path)
        self.lock = Lock()

    def __call__(self, *args, **kwargs):
        # YOLO.predict mutates predictor settings, including per-camera thresholds.
        with self.lock:
            return self.model(*args, **kwargs)


_models = WeakValueDictionary()
_model_lock = Lock()
_snapshot_lock = Lock()


def shared_model(path):
    with _model_lock:
        model = _models.get(path)
        if model is None:
            model = SharedModel(path)
            _models[path] = model
        return model


def build_pipeline(config, root: Path, *, recovery: dict[str, float] | None = None):
    import torch
    from app.detection.detector import UltralyticsDetector
    from app.detection.model_chain import ModelChain
    from app.pipeline import AIPipeline
    from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
    from app.tracking.tracker import ByteTrackTracker
    from app.zones.zone_manager import ZoneManager

    model = ModelChain(config.model_chain, root).load_first_ready(
        lambda _name, path: UltralyticsDetector(
            model_path=str(path), class_names=config.class_names,
            confidence_threshold=config.detector.confidence_threshold,
            iou_threshold=config.detector.iou_threshold,
            model_loader=shared_model,
            device=resolve_device(config.detector.device, torch.cuda.is_available()),
        )
    )
    tracker = ByteTrackTracker(
        class_names=config.class_names, track_high_threshold=config.tracker.track_high_threshold,
        track_low_threshold=config.tracker.track_low_threshold,
        new_track_threshold=config.tracker.new_track_threshold, track_buffer_frames=config.tracker.track_buffer_frames,
        match_threshold=config.tracker.match_threshold,
    )
    association = config.association.person_moto
    states = TrackStateManager(
        class_names=config.class_names, class_groups=config.class_groups,
        class_vote_window=config.tracker.class_vote_window,
        id_recovery_window_frames=config.tracker.id_recovery_window_frames,
        id_recovery_iou_threshold=config.tracker.id_recovery_iou_threshold,
        id_recovery_distance_pixels=config.tracker.id_recovery_distance_pixels,
        person_moto_rules=PersonMotoRules(
            enabled=association.enabled, max_distance_pixels=association.max_distance_pixels,
            minimum_overlap_ratio=association.minimum_overlap_ratio,
            confirmation_frames=association.confirmation_frames, release_frames=association.release_frames,
        ),
        **(recovery or {}),
    )
    return AIPipeline(model.value, tracker, states, ZoneManager([]))


def run_camera(redis: Redis, camera: dict, overrides: list[dict], stop: Event, root: Path,
               region_cooldown: RegionCooldown | None = None, *, presence_observer=None,
               near_moto_observer=None, gathering_observer=None) -> str:
    ai_data = json.loads((root / "config" / "ai.yaml").read_text(encoding="utf-8"))
    events_data = json.loads((root / "config" / "events.yaml").read_text(encoding="utf-8"))
    camera_id = camera["public_id"]
    behavior_data = presence = gathering = None
    legacy_overrides = overrides
    if os.environ.get("ENABLE_BEHAVIOR_TRACKING") == "1":
        behavior_data = camera_behavior_config(root / "config" / "behaviors.yaml", camera_id, overrides)
        settings = presence_settings(behavior_data)
        if settings is not None and settings.enabled:
            presence = LongPresence(settings)
        group_settings = gathering_settings(behavior_data)
        if group_settings is not None and group_settings.enabled:
            gathering = Gathering(group_settings)
        legacy_overrides = [dict(item, config={key: value for key, value in item["config"].items()
                                                if key != "behaviors"}) for item in overrides]
    ai_data, events_data = camera_configuration(ai_data, events_data, camera_id, legacy_overrides)
    cache = root / "ai-worker" / ".runtime" / str(UUID(camera_id))
    cache.mkdir(parents=True, exist_ok=True)
    ai = load_ai_config(config_file(cache, "effective-ai.json", ai_data))
    events = load_events_config(config_file(cache, "effective-events.json", events_data))
    if behavior_data is not None:
        recovery = behavior_data["tracking"]
        pipeline = build_pipeline(ai, root, recovery=recovery)
    else:
        recovery = None
        pipeline = build_pipeline(ai, root)
    session_id = uuid4()
    publisher = LiveFramePublisher(redis, LiveFramePublisherConfig.from_environment(),
                                   camera_id=UUID(camera_id), camera_session_id=session_id)
    source_uri = resolve_source(camera, Path(os.environ["VIDEO_ROOT"]), os.environ)
    is_file = camera["source_type"] == "file"
    source_stop = Event()
    reader = None
    snapshot = {"ai": ai_data, "events": events_data, "rois": camera["rois"], "overrides": overrides}
    if behavior_data is not None:
        snapshot["behaviors"] = behavior_data
    effective_snapshot = json.dumps(snapshot, sort_keys=True)
    config_digest = hashlib.sha256(effective_snapshot.encode("utf-8")).hexdigest()
    behavior_output = None
    if behavior_data is not None and os.environ.get("ENABLE_BEHAVIOR_OUTPUT") == "1":
        behavior_output = BehaviorOutput(
            redis, Path(os.environ["MEDIA_ROOT"]), os.environ["REDIS_EVENT_STREAM"],
            os.environ["REDIS_LIVE_FRAME_PREFIX"], camera_id, session_id, behavior_data, config_digest,
        )
    sampled_replay = is_file and behavior_output is not None and os.environ.get("SIMULATE_VIDEO_LOOP") == "1"
    background_source = sampled_replay or not is_file
    engines = {}
    near_moto_engines = {}
    for roi in camera["rois"]:
        roi_id = roi["public_id"]
        if behavior_data is not None and roi["enabled"]:
            near_settings = roi_near_moto_settings(behavior_data, roi_id, overrides)
            if near_settings is not None and near_settings.enabled:
                near_moto_engines[roi_id] = PersonNearMoto(roi_id, near_settings)
        if (roi["rule_type"] == "loitering" and behavior_data is not None
            and not behavior_data.get("roi_loitering", {"enabled": True})["enabled"]):
            continue
        roi_data = events_data
        for override in legacy_overrides:
            if override["scope"] == "roi" and override["scope_public_id"] == roi["public_id"]:
                validate_scope_override(events_data, override)
                roi_data = merge_config(roi_data, override["config"])
        roi_config = load_events_config(config_file(cache, f"roi-{roi['public_id']}.json", roi_data))
        engines[roi["public_id"]] = SecurityEventEngine(roi_config, region_cooldown=region_cooldown, configuration_checksum=config_digest)

    evidence = None
    archive = Path(os.environ["MEDIA_ROOT"]) / "config-snapshots"
    with _snapshot_lock:
        archive.mkdir(parents=True, exist_ok=True)
        target = archive / f"{config_digest}.json"
        if not target.exists():
            pending_archive = archive / f"{session_id}.tmp"
            pending_archive.write_bytes(effective_snapshot.encode("utf-8"))
            pending_archive.replace(target)
    first_monotonic = time.monotonic()
    base_utc = time.time()
    last_timestamp = base_utc
    last_sequence = 0
    rate_start: tuple[int, float, float] | None = None
    rate_last: tuple[int, float, float] | None = None
    processed_frames = 0
    last_rate_log_at: float | None = None
    max_processing_delay_ms = 0.0

    def log_frame_rates():
        if rate_start is None or rate_last is None:
            return
        first_seq, first_source, first_processed = rate_start
        end_seq, end_source, end_processed = rate_last
        source_elapsed = end_source - first_source
        processed_elapsed = end_processed - first_processed
        rate = {
            "event": "frame_rates", "camera_id": camera_id, "camera_session_id": str(session_id),
            "source_fps": round((end_seq - first_seq) / source_elapsed, 3) if source_elapsed > 0 else None,
            "processed_fps": round((processed_frames - 1) / processed_elapsed, 3) if processed_elapsed > 0 else None,
            "processed_frames": processed_frames,
            "skipped_frames": end_seq - first_seq + 1 - processed_frames,
        }
        if sampled_replay:
            rate["max_processing_delay_ms"] = round(max_processing_delay_ms, 2)
        print(json.dumps(rate), file=sys.stderr, flush=True)

    def emit(transition):
        enriched = evidence.handle_transition(transition)
        enriched.payload["attributes"]["config_snapshot_sha256"] = config_digest
        redis.xadd(os.environ["REDIS_EVENT_STREAM"], {"payload": json.dumps(enriched.payload, ensure_ascii=False)})

    def publish_presence(result, packet=None, *, end_reason=None):
        if behavior_output is not None:
            behavior_output.accept("long_presence", result, end_reason=end_reason)
        if presence_observer is not None:
            presence_observer(session_id, packet, result)
        for phase, occurrences in (("start", result.started), ("end", result.ended)):
            for item in occurrences:
                print(json.dumps({"event": "long_presence", "phase": phase, "camera_id": camera_id,
                                  "camera_session_id": str(session_id), "occurrence_id": str(item.occurrence_id),
                                  "canonical_track_id": f"{session_id}:{item.track_id}",
                                  "observed_duration_ms": item.duration_ms}), file=sys.stderr, flush=True)

    def expire_presence():
        if presence is not None:
            ended = presence.expire(time.monotonic())
            if ended:
                publish_presence(PresenceFrame(ended=ended))

    def publish_near_moto(result: NearMotoFrame, packet=None):
        if behavior_output is not None:
            behavior_output.accept("person_near_moto", result)
        if near_moto_observer is not None:
            near_moto_observer(session_id, packet, result)
        for phase, occurrences in (("start", result.started), ("end", result.ended)):
            for item in occurrences:
                print(json.dumps({
                    "event": "person_near_moto", "phase": phase, "camera_id": camera_id,
                    "camera_session_id": str(session_id), "occurrence_id": str(item.occurrence_id),
                    "roi_id": item.roi_id, "vehicle_track_id": f"{session_id}:{item.vehicle_track_id}",
                    "person_track_ids": [f"{session_id}:{track_id}" for track_id in item.person_track_ids],
                    "observed_duration_ms": item.duration_ms, "end_reason": item.end_reason,
                }), file=sys.stderr, flush=True)

    def expire_near_moto():
        if near_moto_engines:
            wall_clock = datetime.now(UTC)
            at = time.monotonic()
            for engine in near_moto_engines.values():
                result = engine.expire(at, wall_clock)
                if result.ended:
                    publish_near_moto(result)

    def publish_gathering(result: GatheringFrame, packet=None):
        if behavior_output is not None:
            behavior_output.accept("gathering", result)
        if gathering_observer is not None:
            gathering_observer(session_id, packet, result)
        for phase, occurrences in (("start", result.started), ("end", result.ended)):
            for item in occurrences:
                print(json.dumps({
                    "event": "gathering", "phase": phase, "camera_id": camera_id,
                    "camera_session_id": str(session_id), "occurrence_id": str(item.occurrence_id),
                    "group_id": str(item.group_id), "observed_duration_ms": item.duration_ms,
                    "person_track_ids": [f"{session_id}:{track_id}" for track_id in item.person_track_ids],
                    "end_reason": item.end_reason,
                }), file=sys.stderr, flush=True)

    def expire_behavior_observations():
        expire_presence()
        expire_near_moto()
        if gathering is not None:
            result = gathering.expire(time.monotonic())
            if result.ended:
                publish_gathering(result)

    source = MP4VideoSource(source_uri) if is_file else RTSPVideoSource(
        source_uri, reconnect_enabled=ai.video.reconnect_enabled,
        reconnect_initial_delay_seconds=ai.video.reconnect_initial_delay_seconds,
        reconnect_max_delay_seconds=ai.video.reconnect_max_delay_seconds,
        reconnect_backoff_multiplier=ai.video.reconnect_backoff_multiplier,
        clock=time.time, sleeper=source_stop.wait, capture_factory=open_rtsp,
    )
    if sampled_replay:
        source = MP4Replay(source, first_monotonic)
    reader_failed = Event()

    def read_stream():
        try:
            source.run(source_stop)
        except Exception:
            reader_failed.set()

    try:
        if background_source:
            reader = Thread(target=read_stream, daemon=True)
            reader.start()
        while not stop.is_set():
            if reader_failed.is_set():
                raise RuntimeError("Video reader failed")
            # Read EOF before the slot so a concurrently published final packet is not lost.
            source_finished = background_source and source.stopped
            if not is_file and source_finished:
                break
            packet = source.latest() if background_source else source.read()
            if packet is None or packet.frame_number == last_sequence:
                if is_file and (not background_source or source_finished):
                    break
                if not is_file:
                    expire_behavior_observations()
                stop.wait(0.05 if packet is None else 0.01)
                continue
            last_sequence = packet.frame_number
            if is_file and not background_source and stop.wait(
                max(0, first_monotonic + packet.source_time_seconds - time.monotonic())
            ):
                break
            timestamp = base_utc + packet.source_time_seconds if is_file else packet.source_time_seconds
            height, width = packet.frame.shape[:2]
            pipeline.zone_manager = camera_zones(camera["rois"], width, height)
            if engines and evidence is None:
                fps = source.fps if is_file else float(os.environ["RTSP_EVIDENCE_FPS"])
                media_root = Path(os.environ["MEDIA_ROOT"]).resolve()
                output_root = (root / events.media.relative_root).resolve()
                if not output_root.is_relative_to(media_root):
                    raise ValueError("Evidence output must remain below MEDIA_ROOT")
                media_config = replace(events.media, relative_root=output_root.relative_to(media_root))
                evidence = EvidenceManager(
                    media_root, media_config, source_fps=max(1, fps), sampled_replay=sampled_replay
                )
            if evidence is not None:
                evidence.observe_frame(camera_id, timestamp, packet.frame)
            tracking_time = packet.source_time_seconds if is_file else packet.tracking_time_seconds
            result = pipeline.process_frame(
                packet.frame, frame_number=packet.frame_number, observed_at=timestamp,
                tracking_time_seconds=tracking_time if recovery is not None else None,
            )
            behavior_at = tracking_time if tracking_time is not None else timestamp
            captured_at = datetime.fromtimestamp(timestamp, UTC)
            if behavior_output is not None:
                behavior_output.begin_frame(packet.frame, behavior_at, captured_at)
            if presence is not None:
                publish_presence(presence.observe(behavior_at, result.state.observed_tracks), packet)
            if gathering is not None:
                publish_gathering(gathering.observe(behavior_at, result.state.observed_tracks, (width, height)), packet)
            if near_moto_engines:
                for roi_id, engine in near_moto_engines.items():
                    near_result = engine.observe(behavior_at, captured_at, result.state.observed_tracks,
                                                 pipeline.zone_manager.get(roi_id), (width, height))
                    publish_near_moto(near_result, packet)
            if recovery is not None:
                processed_at = time.monotonic()
                if sampled_replay:
                    delay = (processed_at - first_monotonic - packet.source_time_seconds) * 1000
                    max_processing_delay_ms = max(max_processing_delay_ms, delay)
                rate_last = (packet.frame_number, tracking_time if tracking_time is not None else timestamp, processed_at)
                processed_frames += 1
                if rate_start is None:
                    rate_start = rate_last
                    last_rate_log_at = processed_at
                elif last_rate_log_at is not None and processed_at - last_rate_log_at >= 10:
                    log_frame_rates()
                    last_rate_log_at = processed_at
            published = publisher.publish(packet.frame, result, captured_at=captured_at)
            if behavior_output is not None:
                behavior_output.publish_live(published)
            frame = event_frame_from_pipeline(camera_id=camera_id, camera_session_id=str(session_id),
                source_timestamp_utc=timestamp, pipeline_result=result, zone_manager=pipeline.zone_manager)
            for roi_id, engine in engines.items():
                selected = tuple(item for item in frame.observations if item.zone.zone_id == roi_id)
                for transition in engine.process_frame(replace(frame, observations=selected)):
                    emit(transition)
            last_timestamp = timestamp
    finally:
        log_frame_rates()
        source_stop.set()
        if reader is not None:
            reader.join(timeout=15)
            if reader.is_alive():
                raise RuntimeError("Video reader did not stop")
        source.close()
        end_reason = "camera_stopped" if stop.is_set() else "source_ended"
        for engine in near_moto_engines.values():
            near_result = engine.finish(end_reason)
            if near_result.ended:
                publish_near_moto(near_result)
        if gathering is not None:
            gathering_result = gathering.finish(end_reason)
            if gathering_result.ended:
                publish_gathering(gathering_result)
        if presence is not None:
            ended = presence.finish()
            if ended:
                publish_presence(PresenceFrame(ended=ended), end_reason=end_reason)
        if evidence is not None:
            for engine in engines.values():
                ended_at = last_timestamp + engine.config.timing.end_grace_seconds
                for transition in engine.process_frame(EventFrame(camera_id, ended_at, ())):
                    emit(transition)
            evidence.flush()
    return "reload" if stop.is_set() else "eof"


def open_rtsp(source: str):
    import cv2
    return cv2.VideoCapture(source, cv2.CAP_FFMPEG, [
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
        cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000,
    ])

def process_camera(redis, camera, overrides, stop, root, region_cooldown=None):
    region_cooldown = region_cooldown if region_cooldown is not None else RegionCooldown()
    while not stop.is_set():
        outcome = run_camera(redis, camera, overrides, stop, root, region_cooldown)
        if outcome != "eof" or camera["source_type"] != "file" or os.environ.get("SIMULATE_VIDEO_LOOP") != "1":
            return outcome
        if stop.wait(0.1):
            return "reload"


def run() -> None:
    root = Path(__file__).resolve().parents[2]
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    password = os.environ.get("REDIS_PASSWORD", "")
    auth = f":{quote(password, safe='')}@" if password else ""
    url = f"redis://{auth}{os.environ['REDIS_HOST']}:{os.environ['REDIS_PORT']}/{os.environ['REDIS_DATABASE']}"
    with Redis.from_url(url, decode_responses=True, socket_timeout=5, socket_connect_timeout=5) as redis:
        region_cooldown = RegionCooldown()
        fleet = CameraFleet(lambda camera, overrides, end: process_camera(redis, camera, overrides, end, root, region_cooldown))
        try:
            while not stop.is_set():
                Path(os.environ["HEARTBEAT_PATH"]).touch()
                raw = redis.get(os.environ["WORKER_CONFIG_KEY"])
                fleet.reconcile(json.loads(raw) if raw else {"cameras": [], "overrides": []})
                stop.wait(1)
        finally:
            fleet.close()


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        # Source errors may contain camera credentials. Emit only the exception type.
        print(f"AI worker stopped ({type(exc).__name__}).", flush=True)
        raise SystemExit(1) from None
