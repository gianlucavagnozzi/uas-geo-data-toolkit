from __future__ import annotations

import json
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from uas_geo_data_toolkit.geozone_diff import GeoZoneDiffError, compare_files
from uas_geo_data_toolkit.cli import geozone_diff_main


def collection(features):
    return {"type": "FeatureCollection", "features": features}


def feature(identifier, *, geometry=None, properties=None):
    return {
        "type": "Feature",
        "id": identifier,
        "geometry": geometry or {"type": "Point", "coordinates": [10, 20]},
        "properties": properties or {"name": f"zone-{identifier}"},
    }


class GeoZoneDiffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.before = self.root / "before.geojson"
        self.after = self.root / "after.geojson"

    def tearDown(self):
        self.temp.cleanup()

    def write(self, path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def compare(self, before, after, **kwargs):
        self.write(self.before, before)
        self.write(self.after, after)
        return compare_files(self.before, self.after, **kwargs)

    def test_classifies_added_removed_changed_unchanged(self):
        report = self.compare(
            collection([feature("keep"), feature("change"), feature("gone")]),
            collection([feature("keep"), feature("change", properties={"name": "updated"}), feature("new")]),
        )
        self.assertEqual(report["summary"], {"added": 1, "removed": 1, "changed": 1, "unchanged": 1})
        self.assertEqual(report["added"], [{"id": "new"}])
        self.assertEqual(report["removed"], [{"id": "gone"}])
        self.assertEqual(report["changed"][0]["id"], "change")
        self.assertIn("/properties/name", report["changed"][0]["changed_paths"])

    def test_feature_order_does_not_create_changes(self):
        report = self.compare(
            collection([feature(1), feature(2)]),
            collection([feature(2), feature(1)]),
        )
        self.assertEqual(report["summary"], {"added": 0, "removed": 0, "changed": 0, "unchanged": 2})

    def test_geometry_changes_are_reported_by_path(self):
        report = self.compare(
            collection([feature("a")]),
            collection([feature("a", geometry={"type": "Point", "coordinates": [11, 20]})]),
        )
        self.assertIn("/geometry/coordinates/0", report["changed"][0]["changed_paths"])

    def test_feature_id_can_come_from_named_property(self):
        old = {"type": "Feature", "geometry": None, "properties": {"zoneCode": "A"}}
        new = {"type": "Feature", "geometry": None, "properties": {"zoneCode": "B"}}
        report = self.compare(collection([old]), collection([new]), id_property="zoneCode")
        self.assertEqual(report["summary"]["added"], 1)
        self.assertEqual(report["summary"]["removed"], 1)

    def test_duplicate_ids_are_rejected(self):
        with self.assertRaisesRegex(GeoZoneDiffError, "duplicate"):
            self.compare(collection([feature("a"), feature("a")]), collection([]))

    def test_missing_stable_ids_are_rejected(self):
        missing_id = {"type": "Feature", "geometry": None, "properties": {}}
        with self.assertRaisesRegex(GeoZoneDiffError, "needs a string or numeric"):
            self.compare(collection([missing_id]), collection([]))

    def test_non_feature_collection_is_rejected(self):
        with self.assertRaisesRegex(GeoZoneDiffError, "FeatureCollection"):
            self.compare({"type": "Feature", "geometry": None, "properties": {}}, collection([]))

    def test_invalid_geojson_is_rejected(self):
        with self.assertRaisesRegex(GeoZoneDiffError, "not valid GeoJSON"):
            self.compare(collection([feature("a", geometry={"type": "Bogus", "coordinates": []})]), collection([]))

    def test_report_contains_hashes_sources_and_limitations(self):
        report = self.compare(collection([]), collection([feature("a")]), before_source="Authority A", after_source="Authority B")
        self.assertEqual(report["comparison"]["before"]["label"], "Authority A")
        self.assertEqual(len(report["comparison"]["before"]["sha256"]), 64)
        self.assertTrue(report["generated_at"].endswith("Z"))
        self.assertTrue(any("ED-318" in item for item in report["limitations"]))

    def test_cli_writes_report_and_returns_success(self):
        self.write(self.before, collection([feature("a")]))
        self.write(self.after, collection([feature("a"), feature("b")]))
        output = self.root / "report.json"
        self.assertEqual(geozone_diff_main([str(self.before), str(self.after), "--report", str(output)]), 0)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["summary"]["added"], 1)

    def test_cli_returns_error_for_missing_input(self):
        self.write(self.after, collection([]))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(geozone_diff_main([str(self.root / "missing.geojson"), str(self.after)]), 1)

    def test_source_file_hash_changes_with_bytes(self):
        self.write(self.before, collection([]))
        self.write(self.after, collection([]))
        first = compare_files(self.before, self.after)
        self.before.write_text('{"type":"FeatureCollection","features":[] }', encoding="utf-8")
        second = compare_files(self.before, self.after)
        self.assertNotEqual(first["comparison"]["before"]["sha256"], second["comparison"]["before"]["sha256"])


if __name__ == "__main__":
    unittest.main()
