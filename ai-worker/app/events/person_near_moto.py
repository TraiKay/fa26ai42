"""Observe people near a parked motorbike in one camera ROI and session."""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from math import hypot, isfinite
from uuid import UUID, uuid4

from app.geometry.geometry import Bbox, Point
from app.tracking.track_state_manager import TrackSnapshot
from app.zones.zone_manager import Zone


VIETNAM_TIME = timezone(timedelta(hours=7), "Asia/Saigon")


@dataclass(frozen=True, slots=True)
class ScheduleWindow:
    days: tuple[int, ...]
    start_minute: int
    end_minute: int

    def contains(self, captured_at: datetime) -> bool:
        if captured_at.utcoffset() is None:
            raise ValueError("captured_at must include a timezone")
        local = captured_at.astimezone(VIETNAM_TIME)
        minute = local.hour * 60 + local.minute
        day = local.isoweekday()
        if self.start_minute < self.end_minute:
            return day in self.days and self.start_minute <= minute < self.end_minute
        previous_day = 7 if day == 1 else day - 1
        return ((day in self.days and minute >= self.start_minute)
                or (previous_day in self.days and minute < self.end_minute))


@dataclass(frozen=True, slots=True)
class NearMotoSettings:
    enabled: bool
    schedules: tuple[ScheduleWindow, ...]
    distance_ratio: float
    confirm_seconds: float
    parked_seconds: float
    max_motion_ratio: float
    max_observation_gap_seconds: float
    missing_grace_seconds: float
    always_on: bool = False


@dataclass(frozen=True, slots=True)
class NearMotoObservation:
    occurrence_id: UUID
    roi_id: str
    vehicle_track_id: int
    person_track_ids: tuple[int, ...]
    bbox: Bbox
    first_observed_at: float
    started_at: float
    last_observed_at: float
    duration_ms: int
    end_reason: str | None = None


@dataclass(frozen=True, slots=True)
class NearMotoFrame:
    visible: tuple[NearMotoObservation, ...] = ()
    started: tuple[NearMotoObservation, ...] = ()
    ended: tuple[NearMotoObservation, ...] = ()


@dataclass(slots=True)
class _Contact:
    first_seen: float
    last_seen: float
    duration: float = 0.0
    confirmed: bool = False


@dataclass(slots=True)
class _Vehicle:
    anchor: Point
    last_seen: float
    still_seconds: float = 0.0
    episode_seconds: float = 0.0
    contacts: dict[int, _Contact] = field(default_factory=dict)
    signal: NearMotoObservation | None = None


class PersonNearMoto:
    def __init__(self, roi_id: str, settings: NearMotoSettings) -> None:
        self.roi_id = roi_id
        self.settings = settings
        self._vehicles: dict[int, _Vehicle] = {}
        self._previous_at: float | None = None

    def _in_schedule(self, captured_at: datetime) -> bool:
        return self.settings.always_on or any(
            window.contains(captured_at) for window in self.settings.schedules
        )

    def observe(self, at: float, captured_at: datetime, tracks: tuple[TrackSnapshot, ...],
                zone: Zone | None, frame_size: tuple[int, int]) -> NearMotoFrame:
        previous = self._previous_at
        if not isfinite(at) or (previous is not None and at < previous):
            raise ValueError("near-moto timestamp must be finite and nondecreasing")
        self._previous_at = at
        if not self.settings.enabled or zone is None or not zone.enabled or zone.zone_id != self.roi_id:
            return self.finish("rule_disabled")
        if not self._in_schedule(captured_at):
            return self.finish("schedule_closed")

        width, height = frame_size
        diagonal = hypot(width, height)
        bikes = {track.canonical_id: track for track in tracks if track.stable_class_name == "moto"}
        people = {track.canonical_id: track for track in tracks if track.stable_class_name == "person"}
        nearby: dict[int, set[int]] = {}
        for track_id, person in people.items():
            candidates = [bike_id for bike_id, bike in bikes.items()
                          if hypot(person.foot_point[0] - bike.foot_point[0],
                                   person.foot_point[1] - bike.foot_point[1]) <= diagonal * self.settings.distance_ratio]
            if len(candidates) == 1:
                nearby.setdefault(candidates[0], set()).add(track_id)

        visible, started = [], []
        ended = list(self.expire(at, captured_at).ended)
        for vehicle_id, bike in bikes.items():
            if not zone.contains_point(bike.foot_point):
                self._remove_vehicle(vehicle_id, "vehicle_left_roi", ended)
                continue
            point = bike.foot_point[0] / width, bike.foot_point[1] / height
            vehicle = self._vehicles.get(vehicle_id)
            if vehicle is not None:
                dx = width * (point[0] - vehicle.anchor[0])
                dy = height * (point[1] - vehicle.anchor[1])
                if hypot(dx, dy) > diagonal * self.settings.max_motion_ratio:
                    self._remove_vehicle(vehicle_id, "vehicle_moved", ended)
                    vehicle = None
            if vehicle is None:
                self._vehicles[vehicle_id] = _Vehicle(point, at)
                continue
            interval = at - vehicle.last_seen
            within_gap = interval <= self.settings.max_observation_gap_seconds
            consecutive = vehicle.last_seen == previous and within_gap
            vehicle.last_seen = at
            if consecutive:
                vehicle.still_seconds += interval
            elif not within_gap and vehicle.signal is None:
                vehicle.still_seconds = 0
                vehicle.contacts.clear()
            if vehicle.still_seconds + 1e-9 < self.settings.parked_seconds:
                continue

            qualified = nearby.get(vehicle_id, set())
            for person_id, contact in list(vehicle.contacts.items()):
                gap_exceeded = at - contact.last_seen > self.settings.max_observation_gap_seconds
                if (person_id in people and person_id not in qualified
                    or at - contact.last_seen > self.settings.missing_grace_seconds
                    or (not contact.confirmed and person_id not in qualified and gap_exceeded)):
                    del vehicle.contacts[person_id]

            confirmed = []
            observed_continuously = False
            for person_id in sorted(qualified):
                contact = vehicle.contacts.setdefault(person_id, _Contact(at, at))
                contact_gap = at - contact.last_seen
                if contact.last_seen == previous and within_gap:
                    contact.duration += interval
                    observed_continuously |= contact.confirmed
                elif not contact.confirmed and contact_gap > self.settings.max_observation_gap_seconds:
                    contact.first_seen = at
                    contact.duration = 0
                contact.last_seen = at
                if contact.duration + 1e-9 >= self.settings.confirm_seconds:
                    contact.confirmed = True
                if contact.confirmed:
                    confirmed.append(person_id)

            signal = vehicle.signal
            if not confirmed:
                if signal is not None and not any(contact.confirmed for contact in vehicle.contacts.values()):
                    ended.append(replace(signal, end_reason="person_left"))
                    vehicle.signal = None
                continue
            if signal is None:
                vehicle.episode_seconds = max(vehicle.contacts[person].duration for person in confirmed)
            elif observed_continuously:
                vehicle.episode_seconds += interval
            vehicle.signal = NearMotoObservation(
                occurrence_id=signal.occurrence_id if signal else uuid4(), roi_id=self.roi_id,
                vehicle_track_id=vehicle_id, person_track_ids=tuple(confirmed), bbox=bike.bbox,
                first_observed_at=signal.first_observed_at if signal else min(vehicle.contacts[p].first_seen for p in confirmed),
                started_at=signal.started_at if signal else at, last_observed_at=at,
                duration_ms=int((vehicle.episode_seconds + 1e-9) * 1000),
            )
            visible.append(vehicle.signal)
            if signal is None:
                started.append(vehicle.signal)
        return NearMotoFrame(tuple(visible), tuple(started), tuple(ended))

    def expire(self, at: float, captured_at: datetime) -> NearMotoFrame:
        if not self._vehicles:
            return NearMotoFrame()
        if not self._in_schedule(captured_at):
            return self.finish("schedule_closed")
        ended = []
        for vehicle_id, vehicle in list(self._vehicles.items()):
            if at - vehicle.last_seen > self.settings.missing_grace_seconds:
                self._remove_vehicle(vehicle_id, "observation_lost", ended)
            elif vehicle.signal is not None and at - vehicle.signal.last_observed_at > self.settings.missing_grace_seconds:
                ended.append(replace(vehicle.signal, end_reason="observation_lost"))
                vehicle.signal = None
                vehicle.contacts.clear()
        return NearMotoFrame(ended=tuple(ended))

    def _remove_vehicle(self, vehicle_id: int, reason: str, ended: list[NearMotoObservation]) -> None:
        vehicle = self._vehicles.pop(vehicle_id, None)
        if vehicle is not None and vehicle.signal is not None:
            ended.append(replace(vehicle.signal, end_reason=reason))

    def finish(self, reason: str = "source_ended") -> NearMotoFrame:
        ended = []
        for vehicle_id in tuple(self._vehicles):
            self._remove_vehicle(vehicle_id, reason, ended)
        return NearMotoFrame(ended=tuple(ended))
