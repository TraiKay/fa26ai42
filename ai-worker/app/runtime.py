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
from app.media.media_rpc import poll_media_rpc_once
from app.policy_runtime import (
    publish_worker_status,
    resolve_camera_policy,
    scale_geometry_zone,
)
from app.redis_resilience import RedisReconnectPolicy, run_poll_loop_with_redis_reconnect
from app.runtime_config import camera_zones, resolve_source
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
    from app.config.postprocess_config import load_postprocess_config
    from app.detection.cross_class_suppression import TrackAwareCrossClassSuppressor
    from app.detection.detector import UltralyticsDetector
    from app.detection.model_chain import ModelChain
    from app.pipeline import AIPipeline
    from app.tracking.track_state_manager import PersonMotoRules, TrackStateManager
    from app.tracking.tracker import ByteTrackTracker
    from app.zones.zone_manager import ZoneManager

    postprocess = load_postprocess_config(
        root, valid_class_names=set(config.class_names.values())
    )
    suppressor = TrackAwareCrossClassSuppressor(
        postprocess.cross_class_suppression, config.class_names
    )

    model = ModelChain(config.model_chain, root).load_first_ready(
        lambda _name, path: UltralyticsDetector(
            model_path=str(path), class_names=config.class_names,
            confidence_threshold=config.detector.confidence_threshold,
            iou_threshold=config.detector.iou_threshold,
            model_loader=shared_model,
            device=resolve_device(config.detector.device, torch.cuda.is_available()),
            inference_confidence_threshold=(
                min(config.detector.confidence_threshold, config.tracker.track_low_threshold)
                if config.tracker.type == "bytetrack" and config.tracker.track_low_threshold > 0
                else config.detector.confidence_threshold
            ),
        )
    )
    tracker = ByteTrackTracker(
        class_names=config.class_names, track_high_threshold=config.tracker.track_high_threshold,
        track_low_threshold=config.tracker.track_low_threshold,
        new_track_threshold=config.tracker.new_track_threshold, track_buffer_frames=config.tracker.track_buffer_frames,
        match_threshold=config.tracker.match_threshold,
        class_aware=postprocess.cross_class_suppression.class_aware_tracking,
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
    return AIPipeline(
        model.value,
        tracker,
        states,
        ZoneManager([]),
        cross_class_suppressor=suppressor,
    )


def run_camera(redis: Redis, camera: dict, overrides: list[dict], stop: Event, root: Path,
               region_cooldown: RegionCooldown | None = None, *, presence_observer=None,
               near_moto_observer=None, gathering_observer=None, policy_mailbox=None) -> str:
    camera_id = camera["public_id"]
    enable_behaviors = os.environ.get("ENABLE_BEHAVIOR_TRACKING") == "1"
    cache = root / "ai-worker" / ".runtime" / str(UUID(camera_id))
    cache.mkdir(parents=True, exist_ok=True)
    resolved = resolve_camera_policy(
        root, camera, overrides, enable_behavior_tracking=enable_behaviors, tmp_dir=cache
    )
    ai_data, events_data, behavior_data = resolved.ai_data, resolved.events_data, resolved.behavior_data
    ai = load_ai_config(config_file(cache, "effective-ai.json", ai_data))
    events = load_events_config(config_file(cache, "effective-events.json", events_data))
    presence = LongPresence(resolved.presence_settings) if (resolved.presence_settings and resolved.presence_settings.enabled) else None
    gathering = Gathering(resolved.gathering_settings) if (resolved.gathering_settings and resolved.gathering_settings.enabled) else None
    if behavior_data is not None:
        recovery = behavior_data["tracking"]
        pipeline = build_pipeline(ai, root, recovery=recovery)
    else:
        recovery = None
        pipeline = build_pipeline(ai, root)
    session_id = uuid4()
    publisher_config = LiveFramePublisherConfig.from_environment()
    publisher = LiveFramePublisher(redis, publisher_config,
                                   camera_id=UUID(camera_id), camera_session_id=session_id)
    source_uri = resolve_source(camera, Path(os.environ["VIDEO_ROOT"]), os.environ)
    is_file = camera["source_type"] == "file"
    source_stop = Event()
    reader = None

    def archive_snapshot(policy, cam: dict, ovr: list[dict]) -> str:
        snapshot_data = {"ai": policy.ai_data, "events": policy.events_data, "rois": cam["rois"], "overrides": ovr}
        if policy.behavior_data is not None:
            snapshot_data["behaviors"] = policy.behavior_data
        raw_snapshot = json.dumps(snapshot_data, sort_keys=True)
        digest = hashlib.sha256(raw_snapshot.encode("utf-8")).hexdigest()
        archive = Path(os.environ["MEDIA_ROOT"]) / "config-snapshots"
        with _snapshot_lock:
            archive.mkdir(parents=True, exist_ok=True)
            target = archive / f"{digest}.json"
            if not target.exists():
                pending_archive = archive / f"{session_id}.tmp"
                pending_archive.write_bytes(raw_snapshot.encode("utf-8"))
                pending_archive.replace(target)
        return digest

    active_camera = camera
    active_overrides = overrides
    config_digest = archive_snapshot(resolved, active_camera, active_overrides)
    behavior_output = None
    if behavior_data is not None and os.environ.get("ENABLE_BEHAVIOR_OUTPUT") == "1":
        behavior_output = BehaviorOutput(
            redis, Path(os.environ["MEDIA_ROOT"]), os.environ["REDIS_EVENT_STREAM"],
            os.environ["REDIS_LIVE_FRAME_PREFIX"], camera_id, session_id, behavior_data, config_digest,
            live_ttl_seconds=publisher_config.ttl_seconds,
        )
    sampled_replay = is_file and behavior_output is not None and os.environ.get("SIMULATE_VIDEO_LOOP") == "1"
    background_source = sampled_replay or not is_file

    def build_roi_engine(roi: dict, roi_data: dict, digest: str) -> SecurityEventEngine:
        roi_config = load_events_config(config_file(cache, f"roi-{roi['public_id']}.json", roi_data))
        return SecurityEventEngine(roi_config, region_cooldown=region_cooldown, configuration_checksum=digest)

    engines = {
        roi["public_id"]: build_roi_engine(roi, resolved.roi_events_data[roi["public_id"]], config_digest)
        for roi in resolved.security_rois
    }
    security_rois_active = list(resolved.security_rois)
    near_moto_engines = {
        roi_id: PersonNearMoto(roi_id, near_settings)
        for roi_id, (_, near_settings) in resolved.near_moto_rois.items()
    }
    near_moto_zones_meta = {roi_id: roi for roi_id, (roi, _) in resolved.near_moto_rois.items()}

    evidence = None
    applied_at = datetime.now(UTC)
    last_status_published_at: float | None = None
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
        enriched.payload["attributes"].setdefault("config_snapshot_sha256", config_digest)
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
            if background_source and not source_finished and hasattr(source, "wait_latest"):
                packet = source.wait_latest(last_sequence, 0.05)
                source_finished = source.stopped
            else:
                packet = source.latest() if background_source else source.read()
            if packet is None or packet.frame_number == last_sequence:
                if is_file and (not background_source or source_finished):
                    break
                if not is_file:
                    expire_behavior_observations()
                if not (background_source and hasattr(source, "wait_latest")):
                    stop.wait(0.05 if packet is None else 0.01)
                continue
            last_sequence = packet.frame_number
            if is_file and not background_source and stop.wait(
                max(0, first_monotonic + packet.source_time_seconds - time.monotonic())
            ):
                break
            timestamp = base_utc + packet.source_time_seconds if is_file else packet.source_time_seconds
            height, width = packet.frame.shape[:2]
            policy_changed_this_frame = False
            pending_policy = policy_mailbox.take() if policy_mailbox is not None else None
            if pending_policy is not None:
                next_cam, next_ovr = pending_policy
                try:
                    next_policy = resolve_camera_policy(
                        root, next_cam, next_ovr, enable_behavior_tracking=enable_behaviors, tmp_dir=cache
                    )
                    if next_policy.policy_checksum == resolved.policy_checksum:
                        resolved = next_policy
                        active_camera = next_cam
                        active_overrides = next_ovr
                    else:
                        next_roi_configs = {
                            roi["public_id"]: load_events_config(
                                config_file(cache, f"roi-{roi['public_id']}.json", next_policy.roi_events_data[roi["public_id"]])
                            )
                            for roi in next_policy.security_rois
                        }
                        next_digest = archive_snapshot(next_policy, next_cam, next_ovr)
                        config_digest = next_digest
                        if behavior_output is not None and next_policy.behavior_data is not None:
                            behavior_output.update_policy(next_policy.behavior_data, next_digest)
                        next_sec_ids = set(next_roi_configs)
                        for removed_id in tuple(set(engines) - next_sec_ids):
                            closed = engines.pop(removed_id).finish(timestamp, end_reason="rule_disabled")
                            if evidence is not None:
                                for trans in closed:
                                    emit(trans)
                        for roi in next_policy.security_rois:
                            rid = roi["public_id"]
                            if rid in engines:
                                engines[rid].update_policy(next_roi_configs[rid], configuration_checksum=next_digest)
                            else:
                                engines[rid] = SecurityEventEngine(
                                    next_roi_configs[rid], region_cooldown=region_cooldown, configuration_checksum=next_digest
                                )
                        security_rois_active = list(next_policy.security_rois)

                        if presence is not None and (next_policy.presence_settings is None or not next_policy.presence_settings.enabled):
                            ended_presence = presence.finish()
                            if ended_presence:
                                publish_presence(PresenceFrame(ended=ended_presence), end_reason="rule_disabled")
                            presence = None
                        elif presence is None and next_policy.presence_settings is not None and next_policy.presence_settings.enabled:
                            presence = LongPresence(next_policy.presence_settings)
                        elif presence is not None and next_policy.presence_settings is not None:
                            presence.settings = next_policy.presence_settings

                        if gathering is not None and (next_policy.gathering_settings is None or not next_policy.gathering_settings.enabled):
                            ended_gathering = gathering.finish("rule_disabled")
                            if ended_gathering.ended:
                                publish_gathering(ended_gathering)
                            gathering = None
                        elif gathering is None and next_policy.gathering_settings is not None and next_policy.gathering_settings.enabled:
                            gathering = Gathering(next_policy.gathering_settings)
                        elif gathering is not None and next_policy.gathering_settings is not None:
                            gathering.settings = next_policy.gathering_settings

                        next_nm_ids = set(next_policy.near_moto_rois)
                        for removed_nm in tuple(set(near_moto_engines) - next_nm_ids):
                            ended_nm = near_moto_engines.pop(removed_nm).finish("rule_disabled")
                            if ended_nm.ended:
                                publish_near_moto(ended_nm)
                        for rid, (roi, near_settings) in next_policy.near_moto_rois.items():
                            if rid in near_moto_engines:
                                near_moto_engines[rid].settings = near_settings
                            else:
                                near_moto_engines[rid] = PersonNearMoto(rid, near_settings)
                        near_moto_zones_meta = {rid: roi for rid, (roi, _) in next_policy.near_moto_rois.items()}

                        resolved = next_policy
                        active_camera = next_cam
                        active_overrides = next_ovr
                        applied_at = datetime.now(UTC)
                        policy_changed_this_frame = True
                except Exception as exc:
                    print(f"Policy update rejected for {camera_id} ({type(exc).__name__}). Keeping active policy.", file=sys.stderr, flush=True)
                    publish_worker_status(
                        redis, camera_id=camera_id, session_id=str(session_id),
                        applied_policy_checksum=resolved.policy_checksum, applied_at=applied_at,
                        frame_sequence=packet.frame_number, heartbeat_at=datetime.now(UTC),
                        ttl_seconds=resolved.status_ttl_seconds, status="failed", error_code="invalid_policy",
                    )

            pipeline.zone_manager = camera_zones(security_rois_active, width, height)
            if engines and evidence is None:
                fps = source.fps if is_file else float(os.environ["RTSP_EVIDENCE_FPS"])
                media_root = Path(os.environ["MEDIA_ROOT"]).resolve()
                output_root = (root / events.media.relative_root).resolve()
                if not output_root.is_relative_to(media_root):
                    raise ValueError("Evidence output must remain below MEDIA_ROOT")
                media_config = replace(events.media, relative_root=output_root.relative_to(media_root))
                evidence = EvidenceManager(
                    media_root,
                    media_config,
                    source_fps=max(1, fps),
                    sampled_replay=sampled_replay,
                    async_clips=True,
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
                    zone = scale_geometry_zone(near_moto_zones_meta[roi_id], width, height)
                    near_result = engine.observe(behavior_at, captured_at, result.state.observed_tracks,
                                                 zone, (width, height))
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
            now_mono = time.monotonic()
            if (
                policy_changed_this_frame
                or last_status_published_at is None
                or now_mono - last_status_published_at >= resolved.status_publish_interval_seconds
            ):
                publish_worker_status(
                    redis, camera_id=camera_id, session_id=str(session_id),
                    applied_policy_checksum=resolved.policy_checksum, applied_at=applied_at,
                    frame_sequence=packet.frame_number, heartbeat_at=datetime.now(UTC),
                    ttl_seconds=resolved.status_ttl_seconds, status="applied", error_code=None,
                )
                last_status_published_at = now_mono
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
        if stop.is_set() and hasattr(redis, "delete"):
            keys = [f"{publisher_config.redis_key_prefix}:{camera_id}"]
            if behavior_output is not None:
                keys.append(f"{behavior_output.live_prefix}:{camera_id}")
            try:
                redis.delete(*keys)
            except Exception as exc:
                print(
                    f"Could not clear live frames for {camera_id} ({type(exc).__name__}).",
                    file=sys.stderr,
                    flush=True,
                )
    return "reload" if stop.is_set() else "eof"


def open_rtsp(source: str):
    import cv2
    return cv2.VideoCapture(source, cv2.CAP_FFMPEG, [
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
        cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000,
    ])

def process_camera(redis, camera, overrides, stop, root, region_cooldown=None, *, policy_mailbox=None):
    region_cooldown = region_cooldown if region_cooldown is not None else RegionCooldown()
    while not stop.is_set():
        if policy_mailbox is not None:
            active_camera, active_overrides = policy_mailbox.checkout_latest(camera, overrides)
            outcome = run_camera(
                redis,
                active_camera,
                active_overrides,
                stop,
                root,
                region_cooldown,
                policy_mailbox=policy_mailbox,
            )
        else:
            active_camera = camera
            outcome = run_camera(redis, camera, overrides, stop, root, region_cooldown)
        if outcome != "eof" or active_camera["source_type"] != "file" or os.environ.get("SIMULATE_VIDEO_LOOP") != "1":
            return outcome
        if stop.wait(0.1):
            return "reload"


def run() -> None:
    root = Path(__file__).resolve().parents[2]
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    reconnect_policy = RedisReconnectPolicy.from_environment()
    password = os.environ.get("REDIS_PASSWORD", "")
    auth = f":{quote(password, safe='')}@" if password else ""
    url = f"redis://{auth}{os.environ['REDIS_HOST']}:{os.environ['REDIS_PORT']}/{os.environ['REDIS_DATABASE']}"
    with Redis.from_url(url, decode_responses=True, socket_timeout=5, socket_connect_timeout=5) as redis:
        region_cooldown = RegionCooldown()
        fleet = CameraFleet(
            lambda camera, overrides, end, policy_mailbox=None: (
                process_camera(redis, camera, overrides, end, root, region_cooldown, policy_mailbox=policy_mailbox)
                if policy_mailbox is not None
                else process_camera(redis, camera, overrides, end, root, region_cooldown)
            )
        )
        if hasattr(fleet, "enable_hot_policy"):
            fleet.enable_hot_policy()

        def poll_once() -> None:
            raw = redis.get(os.environ["WORKER_CONFIG_KEY"])
            Path(os.environ["HEARTBEAT_PATH"]).touch()
            fleet.reconcile(json.loads(raw) if raw else {"cameras": [], "overrides": []})

        rpc_thread = None
        media_root_raw = os.environ.get("MEDIA_ROOT")
        if media_root_raw:
            media_root = Path(media_root_raw).resolve()

            def run_media_rpc() -> None:
                with Redis.from_url(url, decode_responses=True, socket_timeout=5, socket_connect_timeout=5) as rpc_redis:
                    run_poll_loop_with_redis_reconnect(
                        lambda: poll_media_rpc_once(
                            rpc_redis,
                            media_root=media_root,
                            root=root,
                            reset_sessions=getattr(fleet, "reset_sessions", None),
                            timeout=2,
                        ),
                        reconnect_policy,
                        stop_event=stop,
                        poll_interval_seconds=0.05,
                    )

            rpc_thread = Thread(target=run_media_rpc, daemon=True, name="media-rpc")
            rpc_thread.start()

        try:
            run_poll_loop_with_redis_reconnect(
                poll_once,
                reconnect_policy,
                stop_event=stop,
            )
        finally:
            stop.set()
            if rpc_thread is not None:
                rpc_thread.join(timeout=3)
            fleet.close()


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        # Source errors may contain camera credentials. Emit only the exception type.
        print(f"AI worker stopped ({type(exc).__name__}).", flush=True)
        raise SystemExit(1) from None
