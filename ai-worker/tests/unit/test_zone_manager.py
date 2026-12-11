"""Security ROI tests adapted from the old zone manager suite."""

from __future__ import annotations

import unittest

from app.zones.zone_manager import Zone, ZoneManager


def sample_zone_mapping() -> dict[str, dict[str, object]]:
    return {
        "back_gate": {
            "name": "Cổng sau",
            "rule_type": "intrusion",
            "enabled": True,
            "polygon": [[0, 0], [100, 0], [100, 100], [0, 100]],
            "groups_watched": ["people", "two_wheelers"],
        },
        "walkway": {
            "name": "Lối đi bộ",
            "rule_type": "restricted",
            "enabled": True,
            "polygon": [[110, 0], [210, 0], [210, 100], [110, 100]],
            "groups_forbidden": ["four_wheelers"],
        },
        "lobby": {
            "name": "Sảnh",
            "rule_type": "loitering",
            "enabled": False,
            "polygon": [[0, 110], [100, 110], [100, 210], [0, 210]],
            "groups_watched": ["people"],
            "rule_parameters": {"dwell_seconds": 12},
        },
    }


class TestZone(unittest.TestCase):
    def test_from_mapping_keeps_security_groups(self) -> None:
        zone = Zone.from_mapping("back_gate", sample_zone_mapping()["back_gate"])
        self.assertEqual(zone.rule_type, "intrusion")
        self.assertEqual(zone.groups_watched, frozenset({"people", "two_wheelers"}))
        self.assertFalse(zone.groups_forbidden)

    def test_loitering_keeps_rule_parameters(self) -> None:
        zone = Zone.from_mapping("lobby", sample_zone_mapping()["lobby"])
        self.assertEqual(zone.rule_parameters, {"dwell_seconds": 12})

    def test_contains_foot_point(self) -> None:
        zone = Zone.from_mapping("back_gate", sample_zone_mapping()["back_gate"])
        self.assertTrue(zone.contains_point((50, 50)))
        self.assertFalse(zone.contains_point((150, 50)))
        self.assertFalse(zone.contains_point((0, 50)))

    def test_disabled_zone_contains_nothing(self) -> None:
        zone = Zone.from_mapping("lobby", sample_zone_mapping()["lobby"])
        self.assertFalse(zone.contains_point((50, 150)))

    def test_restricted_rejects_watched_groups(self) -> None:
        data = dict(sample_zone_mapping()["walkway"])
        data["groups_watched"] = ["people"]
        with self.assertRaisesRegex(ValueError, "groups_forbidden"):
            Zone.from_mapping("walkway", data)

    def test_non_restricted_rejects_forbidden_groups(self) -> None:
        data = dict(sample_zone_mapping()["back_gate"])
        data["groups_forbidden"] = ["four_wheelers"]
        with self.assertRaisesRegex(ValueError, "only restricted"):
            Zone.from_mapping("back_gate", data)

    def test_polygon_needs_three_vertices(self) -> None:
        data = dict(sample_zone_mapping()["back_gate"])
        data["polygon"] = [[0, 0], [1, 1]]
        with self.assertRaisesRegex(ValueError, "three vertices"):
            Zone.from_mapping("back_gate", data)


class TestZoneManager(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = ZoneManager.from_mapping(sample_zone_mapping())

    def test_loads_all_zones(self) -> None:
        self.assertEqual(set(self.manager.zones), {"back_gate", "walkway", "lobby"})

    def test_get_by_id(self) -> None:
        self.assertEqual(self.manager.get("walkway").rule_type, "restricted")
        self.assertIsNone(self.manager.get("missing"))

    def test_point_query_returns_matching_enabled_zone(self) -> None:
        self.assertEqual(
            [zone.zone_id for zone in self.manager.get_zones_at_point((50, 50))],
            ["back_gate"],
        )
        self.assertEqual(
            [zone.zone_id for zone in self.manager.get_zones_at_point((150, 50))],
            ["walkway"],
        )

    def test_disabled_zone_is_excluded_from_query(self) -> None:
        self.assertEqual(self.manager.get_zones_at_point((50, 150)), [])

    def test_duplicate_ids_are_rejected(self) -> None:
        zone = Zone.from_mapping("back_gate", sample_zone_mapping()["back_gate"])
        with self.assertRaisesRegex(ValueError, "unique"):
            ZoneManager([zone, zone])

    def test_polygons_are_available_for_visualization(self) -> None:
        polygons = self.manager.get_all_polygons()
        self.assertEqual(polygons["back_gate"].shape, (4, 2))
