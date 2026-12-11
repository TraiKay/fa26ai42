from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

BehaviorKind = Literal["long_presence", "person_near_moto", "gathering"]
RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class BehaviorMedia(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_path: str | None
    clip_path: str | None


class BehaviorTransition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0.0"]
    occurrence_id: UUID
    camera_id: UUID
    camera_session_id: UUID
    roi_id: UUID | None
    kind: BehaviorKind
    lifecycle: Literal["start", "update", "end"]
    sequence: int = Field(ge=1, le=2**63-1, strict=True)
    subject_key: str = Field(max_length=180)
    person_track_ids: list[str] = Field(min_length=1, max_length=500)
    vehicle_track_id: str | None
    group_id: UUID | None
    present_since: AwareDatetime
    started_at: AwareDatetime
    last_observed_at: AwareDatetime
    ended_at: AwareDatetime | None
    end_reason: Literal["person_left", "vehicle_moved", "vehicle_left_roi", "rule_disabled", "schedule_closed",
                        "observation_lost", "group_dispersed", "camera_stopped", "source_ended", "source_failed"] | None
    observed_duration_ms: int = Field(ge=0, le=2**63-1, strict=True)
    risk_level: RiskLevel
    media: BehaviorMedia
    config_checksum: str = Field(pattern="^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def validate_transition(self):
        prefix = f"{self.camera_session_id}:"
        people = self.person_track_ids
        tracks = people + ([self.vehicle_track_id] if self.vehicle_track_id is not None else [])
        if len(tracks) != len(set(tracks)) or any(
            not track.startswith(prefix) or not (suffix := track[len(prefix):]).isascii()
            or not suffix.isdigit() or not 1 <= len(suffix) <= 19 or suffix.startswith("0") for track in tracks
        ):
            raise ValueError("ID đối tượng phải duy nhất và thuộc đúng phiên camera")
        if self.kind == "long_presence":
            valid = len(people) == 1 and all(value is None for value in (self.vehicle_track_id, self.group_id, self.roi_id))
            expected = people[0]
        elif self.kind == "person_near_moto":
            valid = self.vehicle_track_id is not None and self.roi_id is not None and self.group_id is None
            expected = f"{self.roi_id}:{self.vehicle_track_id}"
        else:
            valid = len(people) >= 3 and self.group_id is not None and self.roi_id is None and self.vehicle_track_id is None
            expected = str(self.group_id)
        if not valid or self.subject_key != expected:
            raise ValueError("Subject hành vi không hợp lệ")
        if not self.present_since <= self.started_at <= self.last_observed_at:
            raise ValueError("Thứ tự thời gian không hợp lệ")
        if self.observed_duration_ms > round((self.last_observed_at - self.present_since).total_seconds() * 1000) + 1:
            raise ValueError("Thời lượng quan sát vượt thời gian của lượt")
        if (self.lifecycle == "end") != (self.ended_at is not None) or (self.lifecycle == "end") != (self.end_reason is not None):
            raise ValueError("Lượt kết thúc cần thời gian và lý do")
        if self.ended_at is not None and self.ended_at < self.last_observed_at:
            raise ValueError("Lượt kết thúc trước lần quan sát cuối")
        if (self.sequence == 1) != (self.lifecycle == "start"):
            raise ValueError("Start phải có sequence 1")
        for actual, basename in ((self.media.snapshot_path, "snapshot.jpg"), (self.media.clip_path, "clip.mp4")):
            if actual is not None and actual != f"behaviors/{self.occurrence_id}/{basename}":
                raise ValueError("Đường dẫn bằng chứng không thuộc lượt hành vi")
        return self
