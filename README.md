# UAS Geo Data Toolkit

A small, dependency-free Python command-line tool and library for checking common GeoJSON structure and coordinate errors in UAS data workflows. It runs locally and emits a machine-readable JSON report.

**Status:** early development (`0.3.0`). This project is not an ED-318 implementation and makes no claim of ED-318 conformity.

## Requirements

- Python 3.10–3.13
- No runtime dependencies

## Install and use

```sh
python -m pip install .
uas-geo-validate flight-area.geojson
```

`uas-geo-validate` prints a JSON report. Exit codes: `0` means no errors, `1` means invalid GeoJSON, and `2` means the report could not be written. Warnings do not make a document invalid.

```sh
uas-geo-validate flight-area.geojson --report report.json
cat flight-area.geojson | uas-geo-validate -
```

The library API is also available:

```python
from uas_geo_data_toolkit import validate_file

report = validate_file("flight-area.geojson")
print(report.valid, report.to_json())
```

Convert a KML file to a GeoJSON FeatureCollection:

```sh
uas-kml-to-geojson zones.kml --output zones.geojson
cat zones.kml | uas-kml-to-geojson - > zones.geojson
```

The converter handles KML `Placemark` elements containing Point, LineString, Polygon, or MultiGeometry content. It carries placemark names, descriptions, IDs, and simple `ExtendedData` values into GeoJSON features. Folder hierarchy, styles, camera/time metadata, network links, and other KML geometries such as models or Google extension tracks are not converted. Coordinates are not transformed: the KML longitude/latitude values are retained and must already be suitable for GeoJSON. KML altitude modes and vertical datums are not mapped; verify altitude meaning before using third coordinates downstream. Ring order is preserved without reorientation. Conversion does not establish ED-318 or operational compliance.

Compare two locally available GeoJSON `FeatureCollection` snapshots and save a change report:

```sh
uas-geozone-diff zones-before.geojson zones-after.geojson \
  --before-source "Authority feed, captured 2026-11-01" \
  --after-source "Authority feed, captured 2026-12-01" \
  --report zones-diff.json
```

The comparison requires each feature to have a unique stable `Feature.id`. If IDs are instead stored in a property, pass `--id-property zoneCode`. The report lists additions, removals, and changed JSON paths for matching features, and includes the exact input file hashes (SHA-256), file paths, supplied source labels, and report generation time. Feature ordering and top-level collection metadata do not affect the feature change counts. Files are read locally; this command does not download sources or retain snapshots for you.

This is a structural diff, not a geozone interpretation or monitoring service. It does not evaluate effective periods, schedules, vertical limits, legal meaning, authorization to fly, freshness of a source, or completeness of a national dataset. Source labels are supplied by the user and are not independently verified. It does not establish ED-318 conformity.

## What is checked

- Top-level GeoJSON type, feature collections, features, and all seven geometry types.
- Required arrays and nested feature structure.
- Positions with at least longitude and latitude, finite numeric values, and longitude/latitude bounds.
- Minimum line and ring lengths, closed polygon rings, and 2D/3D bounding boxes.
- Feature property types and optional feature identifiers.
- KML Placemark geometry conversion and simple ExtendedData preservation.
- Added, removed, and modified features across GeoJSON snapshot pairs with stable IDs.

This is a structural and coordinate sanity checker. It does not check every RFC 7946 semantic rule, topology, coordinate reference systems outside WGS 84, UAS operational constraints, or aviation regulations. Review the report and the source data before operational use.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

GitHub Actions runs the test suite on Python 3.10–3.13. Contributions and bug reports are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
