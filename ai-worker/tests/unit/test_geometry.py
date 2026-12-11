"""Behavior tests adapted from the old geometry suite."""

from __future__ import annotations

import unittest

import numpy as np

from app.geometry.geometry import (
    angle_difference,
    calculate_angle_degrees,
    calculate_direction_vector,
    calculate_iou,
    calculate_overlap_ratio,
    get_bbox_anchor,
    is_direction_valid,
    point_in_polygon,
    point_in_polygon_numpy,
)


class TestPointInPolygon(unittest.TestCase):
    def setUp(self) -> None:
        self.square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]

    def test_point_inside_square(self) -> None:
        self.assertTrue(point_in_polygon((5, 5), self.square))

    def test_point_outside_square(self) -> None:
        self.assertFalse(point_in_polygon((15, 5), self.square))

    def test_point_on_edge_is_outside(self) -> None:
        self.assertFalse(point_in_polygon((0, 5), self.square))

    def test_invalid_polygon_is_outside(self) -> None:
        self.assertFalse(point_in_polygon((1, 1), [(0, 0), (2, 2)]))

    def test_complex_polygon(self) -> None:
        polygon = [(0, 0), (5, 0), (5, 5), (10, 5), (10, 10), (0, 10)]
        self.assertTrue(point_in_polygon((2, 2), polygon))
        self.assertFalse(point_in_polygon((7, 2), polygon))
        self.assertTrue(point_in_polygon((7, 7), polygon))

    def test_numpy_adapter(self) -> None:
        polygon = np.asarray(self.square)
        self.assertTrue(point_in_polygon_numpy((5, 5), polygon))
        self.assertFalse(point_in_polygon_numpy((15, 15), polygon))

    def test_numpy_adapter_rejects_wrong_shape(self) -> None:
        with self.assertRaisesRegex(ValueError, "shape"):
            point_in_polygon_numpy((5, 5), np.asarray([1, 2, 3]))


class TestVectorAndAngle(unittest.TestCase):
    def test_direction_vectors(self) -> None:
        np.testing.assert_array_equal(calculate_direction_vector((10, 5), (5, 5)), [5, 0])
        np.testing.assert_array_equal(calculate_direction_vector((5, 10), (5, 5)), [0, 5])
        np.testing.assert_array_equal(calculate_direction_vector((10, 10), (5, 5)), [5, 5])

    def test_image_coordinate_angles(self) -> None:
        self.assertAlmostEqual(calculate_angle_degrees(np.asarray([1, 0])), 0)
        self.assertAlmostEqual(calculate_angle_degrees(np.asarray([0, 1])), 90)
        self.assertAlmostEqual(calculate_angle_degrees(np.asarray([-1, 0])), 180)
        self.assertAlmostEqual(calculate_angle_degrees(np.asarray([0, -1])), 270)

    def test_angle_difference_wraps(self) -> None:
        self.assertEqual(angle_difference(90, 90), 0)
        self.assertEqual(angle_difference(0, 180), 180)
        self.assertAlmostEqual(angle_difference(10, 350), 20)

    def test_direction_tolerance_is_inclusive(self) -> None:
        self.assertTrue(is_direction_valid(120, 90, 30))
        self.assertFalse(is_direction_valid(121, 90, 30))


class TestBoundingBoxes(unittest.TestCase):
    def test_named_anchors(self) -> None:
        bbox = (0, 0, 100, 100)
        self.assertEqual(get_bbox_anchor(bbox), (50, 100))
        self.assertEqual(get_bbox_anchor(bbox, "center"), (50, 50))
        self.assertEqual(get_bbox_anchor(bbox, "top_center"), (50, 0))

    def test_unknown_anchor_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported anchor"):
            get_bbox_anchor((0, 0, 10, 10), "left")

    def test_iou(self) -> None:
        self.assertEqual(calculate_iou((0, 0, 10, 10), (20, 20, 30, 30)), 0)
        self.assertEqual(calculate_iou((0, 0, 10, 10), (0, 0, 10, 10)), 1)
        self.assertAlmostEqual(
            calculate_iou((0, 0, 10, 10), (5, 5, 15, 15)),
            25 / 175,
        )

    def test_overlap_ratio(self) -> None:
        self.assertEqual(calculate_overlap_ratio((0, 0, 10, 10), (20, 20, 30, 30)), 0)
        self.assertEqual(calculate_overlap_ratio((0, 0, 0, 0), (0, 0, 10, 10)), 0)
        self.assertEqual(calculate_overlap_ratio((2, 2, 6, 6), (0, 0, 10, 10)), 1)
