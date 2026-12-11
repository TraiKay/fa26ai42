from __future__ import annotations

from app.config.postprocess_config import CrossClassSuppressionConfig
from app.detection.cross_class_suppression import TrackAwareCrossClassSuppressor
from app.detection.detector import Detection
from app.tracking.track_state_manager import TrackSnapshot

CLASS_NAMES = {0: "moto", 1: "truck", 2: "bus", 3: "person", 4: "car"}


def make_config(**overrides) -> CrossClassSuppressionConfig:
    base = {
        "enabled": True,
        "class_pairs": (frozenset({"person", "moto"}),),
        "same_box_iou_threshold": 0.65,
        "containment_overlap_ratio": 0.75,
        "track_match_iou_threshold": 0.35,
        "track_match_overlap_ratio": 0.70,
        "min_established_track_frames": 3,
        "mature_track_lock_frames": 5,
        "track_grace_frames": 4,
        "relabel_single_class_flips": True,
    }
    base.update(overrides)
    return CrossClassSuppressionConfig(**base)


def make_track(canonical_id: int, class_name: str, bbox: tuple[float, float, float, float]) -> TrackSnapshot:
    class_id = 3 if class_name == "person" else 0
    group = "people" if class_name == "person" else "two_wheelers"
    x1, y1, x2, y2 = bbox
    return TrackSnapshot(
        canonical_id=canonical_id,
        bbox=bbox,
        confidence=0.85,
        stable_class_id=class_id,
        stable_class_name=class_name,
        group=group,
        foot_point=((x1 + x2) / 2.0, y2),
        class_votes={class_id: 3},
        raw_track_ids=frozenset({canonical_id}),
    )


def test_suppresses_high_conf_duplicate_moto_on_established_person_track() -> None:
    suppressor = TrackAwareCrossClassSuppressor(make_config(), CLASS_NAMES)
    box = (100.0, 60.0, 150.0, 180.0)
    for frame in range(1, 4):
        suppressor.observe_tracks([make_track(1, "person", box)], frame_number=frame)

    filtered = suppressor.filter_detections(
        [
            Detection((101.0, 62.0, 149.0, 179.0), 0.35, 3, "person"),
            Detection((99.0, 60.0, 151.0, 181.0), 0.82, 0, "moto"),
        ],
        frame_number=4,
    )
    assert [(det.class_name, round(det.confidence, 2)) for det in filtered] == [("person", 0.35)]


def test_suppresses_unbacked_moto_containing_upper_body_of_established_person() -> None:
    suppressor = TrackAwareCrossClassSuppressor(make_config(), CLASS_NAMES)
    standing = (358.0, 55.0, 412.0, 157.0)
    for frame in range(1, 4):
        suppressor.observe_tracks([make_track(1, "person", standing)], frame_number=frame)

    filtered = suppressor.filter_detections(
        [
            Detection((367.0, 54.0, 407.0, 108.0), 0.41, 3, "person"),
            Detection((359.0, 56.0, 408.0, 155.0), 0.65, 0, "moto"),
        ],
        frame_number=4,
    )
    assert [det.class_name for det in filtered] == ["person"]


def test_preserves_independent_person_and_moto_tracks_for_near_moto() -> None:
    suppressor = TrackAwareCrossClassSuppressor(make_config(), CLASS_NAMES)
    person_box = (208.0, 66.0, 255.0, 134.0)
    moto_box = (205.0, 77.0, 262.0, 203.0)
    for frame in range(1, 4):
        suppressor.observe_tracks(
            [make_track(1, "moto", moto_box), make_track(2, "person", person_box)],
            frame_number=frame,
        )

    filtered = suppressor.filter_detections(
        [
            Detection(moto_box, 0.86, 0, "moto"),
            Detection(person_box, 0.38, 3, "person"),
        ],
        frame_number=4,
    )
    assert sorted(det.class_name for det in filtered) == ["moto", "person"]


def test_suppresses_weak_person_overlap_on_established_parked_moto() -> None:
    suppressor = TrackAwareCrossClassSuppressor(make_config(), CLASS_NAMES)
    moto_box = (188.0, 96.0, 265.0, 198.0)
    for frame in range(1, 4):
        suppressor.observe_tracks([make_track(1, "moto", moto_box)], frame_number=frame)

    filtered = suppressor.filter_detections(
        [
            Detection((187.0, 89.0, 264.0, 200.0), 0.19, 3, "person"),
            Detection(moto_box, 0.49, 0, "moto"),
        ],
        frame_number=4,
    )
    assert [det.class_name for det in filtered] == ["moto"]


def test_relabels_temporary_single_class_flip_and_locks_mature_track_class() -> None:
    suppressor = TrackAwareCrossClassSuppressor(make_config(), CLASS_NAMES)
    box = (360.0, 72.0, 426.0, 178.0)
    for frame in range(1, 6):
        suppressor.observe_tracks([make_track(1, "person", box)], frame_number=frame)
    # Even if stable_class_name briefly flips downstream, mature track stays locked as person in memory.
    suppressor.observe_tracks([make_track(1, "moto", box)], frame_number=6)

    flipped = suppressor.filter_detections([Detection(box, 0.81, 0, "moto")], frame_number=7)
    assert [(det.class_id, det.class_name) for det in flipped] == [(3, "person")]

    # Past track_grace_frames (4), track expires and new raw detection passes unmodified.
    expired = suppressor.filter_detections([Detection(box, 0.81, 0, "moto")], frame_number=12)
    assert [(det.class_id, det.class_name) for det in expired] == [(0, "moto")]

    suppressor.observe_tracks([make_track(2, "person", box)], frame_number=13)
    suppressor.reset()
    disabled = TrackAwareCrossClassSuppressor(make_config(enabled=False), CLASS_NAMES)
    assert len(disabled.filter_detections([Detection(box, 0.9, 0, "moto")], frame_number=1)) == 1


def test_preserves_high_conf_person_overlapping_parked_moto_but_still_suppresses_unbacked_moto() -> None:
    cfg = make_config(containment_exempt_min_confidence=(("person", "moto", 0.70),))
    suppressor = TrackAwareCrossClassSuppressor(cfg, CLASS_NAMES)
    moto_box = (188.0, 96.0, 265.0, 230.0)
    person_box = (195.0, 66.0, 245.0, 230.0)
    for frame in range(1, 4):
        suppressor.observe_tracks([make_track(1, "moto", moto_box)], frame_number=frame)

    kept_high = suppressor.filter_detections(
        [
            Detection(moto_box, 0.82, 0, "moto"),
            Detection(person_box, 0.78, 3, "person"),
        ],
        frame_number=4,
    )
    assert sorted(det.class_name for det in kept_high) == ["moto", "person"]

    suppressed_weak = suppressor.filter_detections(
        [
            Detection(moto_box, 0.82, 0, "moto"),
            Detection(person_box, 0.45, 3, "person"),
        ],
        frame_number=4,
    )
    assert [det.class_name for det in suppressed_weak] == ["moto"]

    # Opposite direction remains suppressed regardless of high moto confidence on an established person track.
    person_suppressor = TrackAwareCrossClassSuppressor(cfg, CLASS_NAMES)
    for frame in range(1, 4):
        person_suppressor.observe_tracks([make_track(2, "person", person_box)], frame_number=frame)
    filtered_moto = person_suppressor.filter_detections(
        [
            Detection(person_box, 0.65, 3, "person"),
            Detection(moto_box, 0.88, 0, "moto"),
        ],
        frame_number=4,
    )
    assert [det.class_name for det in filtered_moto] == ["person"]

