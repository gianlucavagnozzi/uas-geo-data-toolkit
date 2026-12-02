import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from uas_geo_data_toolkit import KMLConversionError, kml_to_geojson
from uas_geo_data_toolkit.cli import kml_main


KML_NS = "http://www.opengis.net/kml/2.2"


class KMLConversionTests(unittest.TestCase):
    def test_point_metadata_and_extended_data(self):
        source = f'''<kml xmlns="{KML_NS}"><Document><Placemark id="zone-1">
          <name>Test area</name><description>Temporary zone</description>
          <ExtendedData><Data name="category"><value>restricted</value></Data></ExtendedData>
          <Point><coordinates>12.5,41.9,100</coordinates></Point>
        </Placemark></Document></kml>'''
        result = kml_to_geojson(source)
        feature = result["features"][0]
        self.assertEqual(result["type"], "FeatureCollection")
        self.assertEqual(feature["id"], "zone-1")
        self.assertEqual(feature["properties"], {"name": "Test area", "description": "Temporary zone", "category": "restricted"})
        self.assertEqual(feature["geometry"], {"type": "Point", "coordinates": [12.5, 41.9, 100.0]})

    def test_simple_namespace_free_kml(self):
        result = kml_to_geojson("<kml><Placemark><Point><coordinates>1,2</coordinates></Point></Placemark></kml>")
        self.assertEqual(result["features"][0]["geometry"]["coordinates"], [1.0, 2.0])

    def test_polygon_with_hole_preserves_ring_order(self):
        source = f'''<kml xmlns="{KML_NS}"><Placemark><Polygon>
          <outerBoundaryIs><LinearRing><coordinates>0,0 4,0 4,4 0,4 0,0</coordinates></LinearRing></outerBoundaryIs>
          <innerBoundaryIs><LinearRing><coordinates>1,1 2,1 2,2 1,2 1,1</coordinates></LinearRing></innerBoundaryIs>
        </Polygon></Placemark></kml>'''
        rings = kml_to_geojson(source)["features"][0]["geometry"]["coordinates"]
        self.assertEqual(len(rings), 2)
        self.assertEqual(rings[0][0], [0.0, 0.0])
        self.assertEqual(rings[1][0], [1.0, 1.0])

    def test_homogeneous_multi_geometry_becomes_multi_point(self):
        source = f'''<kml xmlns="{KML_NS}"><Placemark><MultiGeometry>
          <Point><coordinates>1,2</coordinates></Point><Point><coordinates>3,4</coordinates></Point>
        </MultiGeometry></Placemark></kml>'''
        geometry = kml_to_geojson(source)["features"][0]["geometry"]
        self.assertEqual(geometry["type"], "MultiPoint")
        self.assertEqual(geometry["coordinates"], [[1.0, 2.0], [3.0, 4.0]])

    def test_mixed_multi_geometry_becomes_geometry_collection(self):
        source = f'''<kml xmlns="{KML_NS}"><Placemark><MultiGeometry>
          <Point><coordinates>1,2</coordinates></Point>
          <LineString><coordinates>1,2 3,4</coordinates></LineString>
        </MultiGeometry></Placemark></kml>'''
        geometry = kml_to_geojson(source)["features"][0]["geometry"]
        self.assertEqual(geometry["type"], "GeometryCollection")
        self.assertEqual([item["type"] for item in geometry["geometries"]], ["Point", "LineString"])

    def test_placemark_without_geometry_is_null_feature(self):
        result = kml_to_geojson("<kml><Placemark><name>Metadata only</name></Placemark></kml>")
        self.assertIsNone(result["features"][0]["geometry"])

    def test_schema_simple_data_is_preserved(self):
        source = f'''<kml xmlns="{KML_NS}"><Placemark><ExtendedData><SchemaData>
          <SimpleData name="height">25</SimpleData>
        </SchemaData></ExtendedData><Point><coordinates>1,2</coordinates></Point></Placemark></kml>'''
        feature = kml_to_geojson(source)["features"][0]
        self.assertEqual(feature["properties"]["height"], "25")

    def test_invalid_coordinate_range_is_rejected(self):
        source = "<kml><Placemark><Point><coordinates>181,2</coordinates></Point></Placemark></kml>"
        with self.assertRaisesRegex(KMLConversionError, "longitude"):
            kml_to_geojson(source)

    def test_unclosed_polygon_ring_is_rejected(self):
        source = "<kml><Placemark><Polygon><outerBoundaryIs><LinearRing><coordinates>0,0 1,0 1,1 0,1</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark></kml>"
        with self.assertRaisesRegex(KMLConversionError, "closed"):
            kml_to_geojson(source)

    def test_multiple_outer_rings_are_rejected(self):
        ring = "<outerBoundaryIs><LinearRing><coordinates>0,0 1,0 1,1 0,0</coordinates></LinearRing></outerBoundaryIs>"
        with self.assertRaisesRegex(KMLConversionError, "exactly one"):
            kml_to_geojson(f"<kml><Placemark><Polygon>{ring}{ring}</Polygon></Placemark></kml>")

    def test_doctype_and_entities_are_rejected(self):
        source = '<!DOCTYPE kml [<!ENTITY x "hello">]><kml><Placemark><name>&x;</name></Placemark></kml>'
        with self.assertRaisesRegex(KMLConversionError, "DOCTYPE"):
            kml_to_geojson(source)

    def test_utf16_doctype_is_rejected(self):
        source = '<!DOCTYPE kml [<!ENTITY x "hello">]><kml><Placemark><name>&x;</name></Placemark></kml>'.encode("utf-16")
        with self.assertRaisesRegex(KMLConversionError, "DOCTYPE"):
            kml_to_geojson(source)

    def test_extended_data_name_collision_is_rejected(self):
        source = "<kml><Placemark><name>Title</name><ExtendedData><Data name=\"name\"><value>Other</value></Data></ExtendedData></Placemark></kml>"
        with self.assertRaisesRegex(KMLConversionError, "reserved ExtendedData"):
            kml_to_geojson(source)

    def test_invalid_xml_root_namespace_and_empty_document_are_rejected(self):
        for source, expected in (
            ("<kml>", "invalid XML"),
            ("<not-kml/>", "root element"),
            ('<kml xmlns="urn:other"/>', "namespace"),
            ("<kml/>", "no Placemark"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(KMLConversionError, expected):
                kml_to_geojson(source)

    def test_google_track_geometry_is_not_silently_discarded(self):
        source = '<kml xmlns:gx="http://www.google.com/kml/ext/2.2"><Placemark><gx:Track/></Placemark></kml>'
        with self.assertRaisesRegex(KMLConversionError, "Track"):
            kml_to_geojson(source)

    def test_model_geometry_is_not_silently_discarded(self):
        with self.assertRaisesRegex(KMLConversionError, "Model"):
            kml_to_geojson("<kml><Placemark><Model/></Placemark></kml>")

    def test_cli_writes_geojson_to_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "input.kml"
            output_path = Path(temp_dir) / "output.geojson"
            input_path.write_text("<kml><Placemark><Point><coordinates>1,2</coordinates></Point></Placemark></kml>", encoding="utf-8")
            self.assertEqual(kml_main([str(input_path), "--output", str(output_path)]), 0)
            result = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(result["features"][0]["geometry"]["type"], "Point")

    def test_cli_reads_standard_input_and_reports_conversion_errors(self):
        stdin = io.TextIOWrapper(io.BytesIO(b"<kml><Placemark><Point><coordinates>1,2</coordinates></Point></Placemark></kml>"), encoding="utf-8")
        output = io.StringIO()
        with patch("sys.stdin", stdin), patch("sys.stdout", output):
            self.assertEqual(kml_main(["-"]), 0)
        self.assertEqual(json.loads(output.getvalue())["type"], "FeatureCollection")

        output_error = io.StringIO()
        with patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"<bad"), encoding="utf-8")), patch("sys.stderr", output_error):
            self.assertEqual(kml_main(["-"]), 1)
        self.assertIn("conversion failed", output_error.getvalue())


if __name__ == "__main__":
    unittest.main()
