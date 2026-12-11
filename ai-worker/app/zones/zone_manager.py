"""Security ROI data and point lookup derived from the old zone manager."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from collections.abc import Mapping
from typing import Any, Literal

import numpy as np

from app.geometry.geometry import Point, point_in_polygon

RuleType = Literal["intrusion", "restricted", "loitering"]


@dataclass(frozen=True, slots=True)
class Zone:
    """One security ROI with exactly one primary rule type."""

    zone_id: str
    name: str
    rule_type: RuleType
    polygon: tuple[Point, ...]
    enabled: bool = True
    groups_watched: frozenset[str] = field(default_factory=frozenset)
    groups_forbidden: frozenset[str] = field(default_factory=frozenset)
    rule_parameters: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        if len(self.polygon) < 3:
            raise ValueError("zone polygon must have at least three vertices")
        if self.rule_type not in {"intrusion", "restricted", "loitering"}:
            raise ValueError(f"unsupported rule_type: {self.rule_type}")
        if self.rule_type == "restricted" and self.groups_watched:
            raise ValueError("restricted zones use groups_forbidden, not groups_watched")
        if self.rule_type != "restricted" and self.groups_forbidden:
            raise ValueError("only restricted zones use groups_forbidden")
        object.__setattr__(self, "rule_parameters", MappingProxyType(dict(self.rule_parameters)))

    @classmethod
    def from_mapping(cls, zone_id: str, data: dict[str, Any]) -> "Zone":
        """Build a validated Zone from storage/config data."""

        return cls(
            zone_id=zone_id,
            name=str(data.get("name", zone_id)),
            rule_type=data["rule_type"],
            polygon=tuple((float(x), float(y)) for x, y in data["polygon"]),
            enabled=bool(data.get("enabled", True)),
            groups_watched=frozenset(data.get("groups_watched", [])),
            groups_forbidden=frozenset(data.get("groups_forbidden", [])),
            rule_parameters=data.get("rule_parameters", {}),
        )

    def contains_point(self, point: Point) -> bool:
        """Return whether an enabled zone strictly contains a point."""

        return self.enabled and point_in_polygon(point, self.polygon)

    @property
    def np_polygon(self) -> np.ndarray:
        """Return polygon vertices for OpenCV/visualization adapters."""

        return np.asarray(self.polygon, dtype=np.float32)


class ZoneManager:
    """Index security ROIs and answer point queries without applying rules."""

    def __init__(self, zones: list[Zone]) -> None:
        zone_ids = [zone.zone_id for zone in zones]
        if len(zone_ids) != len(set(zone_ids)):
            raise ValueError("zone_id values must be unique")
        self._zones = {zone.zone_id: zone for zone in zones}

    @classmethod
    def from_mapping(cls, zones: dict[str, dict[str, Any]]) -> "ZoneManager":
        """Build a manager from a mapping keyed by zone ID."""

        return cls([Zone.from_mapping(zone_id, data) for zone_id, data in zones.items()])

    @property
    def zones(self) -> dict[str, Zone]:
        """Return a shallow copy so callers cannot replace internal entries."""

        return dict(self._zones)

    def get(self, zone_id: str) -> Zone | None:
        """Return a zone by ID."""

        return self._zones.get(zone_id)

    def get_zones_at_point(self, point: Point) -> list[Zone]:
        """Return all enabled zones that strictly contain point."""

        return [zone for zone in self._zones.values() if zone.contains_point(point)]

    def get_all_polygons(self) -> dict[str, np.ndarray]:
        """Return all polygons for visualization."""

        return {zone_id: zone.np_polygon for zone_id, zone in self._zones.items()}
