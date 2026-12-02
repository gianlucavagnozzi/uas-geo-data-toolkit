import json
import math
import tempfile
import unittest
from pathlib import Path

from uas_geo_data_toolkit import validate_data, validate_file


class ValidatorTests(unittest.TestCase):
    def test_valid_point_feature_collection(self):
        report = validate_data({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [12.5, 41.9]}, "properties": {"name": "test"}}]})
        self.assertTrue(report.valid)
        self.assertEqual(report.errors, 0)

    def test_geometry_root_and_3d_position(self):
        self.assertTrue(validate_data({"type": "Point", "coordinates": [12, 41, 100]}).valid)

    def test_bad_longitude_and_latitude_are_reported(self):
        report = validate_data({"type": "Point", "coordinates": [181, 91]})
        self.assertFalse(report.valid)
        self.assertEqual(report.errors, 2)
        self.assertTrue(all(i.path == "$.coordinates" for i in report.issues))

    def test_boolean_and_non_finite_coordinates_are_rejected(self):
        for coordinates in ([True, 1], [math.inf, 0], [1]):
            with self.subTest(coordinates=coordinates):
                self.assertFalse(validate_data({"type": "Point", "coordinates": coordinates}).valid)

    def test_unclosed_polygon_ring_is_rejected(self):
        ring = [[0, 0], [1, 0], [1, 1], [0, 1]]
        report = validate_data({"type": "Polygon", "coordinates": [ring]})
        self.assertFalse(report.valid)
        self.assertIn("must be closed", report.issues[-1].message)

    def test_polygon_requires_exterior_ring(self):
        self.assertFalse(validate_data({"type": "Polygon", "coordinates": []}).valid)

    def test_feature_requires_geometry_member(self):
        self.assertFalse(validate_data({"type": "Feature", "properties": {}}).valid)

    def test_boolean_feature_id_is_rejected(self):
        report = validate_data({"type": "Feature", "geometry": None, "properties": {}, "id": True})
        self.assertFalse(report.valid)

    def test_non_finite_feature_id_is_rejected(self):
        self.assertFalse(validate_data({"type": "Feature", "geometry": None, "properties": {}, "id": math.nan}).valid)

    def test_large_integer_does_not_crash_number_validation(self):
        report = validate_data({"type": "Point", "coordinates": [10**400, 0]})
        self.assertFalse(report.valid)

    def test_missing_properties_is_warning_only(self):
        report = validate_data({"type": "Feature", "geometry": None})
        self.assertTrue(report.valid)
        self.assertEqual(report.warnings, 1)

    def test_feature_collection_requires_array(self):
        self.assertFalse(validate_data({"type": "FeatureCollection", "features": {}}).valid)

    def test_bbox_requires_ordered_finite_bounds(self):
        self.assertFalse(validate_data({"type": "Point", "coordinates": [0, 0], "bbox": [2, 0, 1, 1]}).valid)
        self.assertFalse(validate_data({"type": "Point", "coordinates": [0, 0], "bbox": [0, 0, math.nan, 1]}).valid)

    def test_nested_geometry_collection(self):
        data = {"type": "GeometryCollection", "geometries": [{"type": "LineString", "coordinates": [[0, 0], [1, 1]]}]}
        self.assertTrue(validate_data(data).valid)

    def test_report_json_is_machine_readable(self):
        report = validate_data({"type": "Point", "coordinates": [0, 0]}, source="sample.geojson")
        parsed = json.loads(report.to_json())
        self.assertTrue(parsed["valid"])
        self.assertEqual(parsed["source"], "sample.geojson")

    def test_file_parse_error_returns_report(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = Path(temp_dir) / "bad.json"
            file_path.write_text("{broken", encoding="utf-8")
            report = validate_file(file_path)
        self.assertFalse(report.valid)
        self.assertIn("invalid JSON", report.issues[0].message)


if __name__ == "__main__":
    unittest.main()
