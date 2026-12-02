# Changelog

## 0.3.0

- Add `uas-geozone-diff` to compare local GeoJSON FeatureCollection snapshots by unique stable feature IDs.
- Report added, removed, unchanged, and changed features with JSON Pointer-like changed paths, input SHA-256 hashes, source labels, and report generation time.
- Document comparison limits: no source fetching, schedule/validity interpretation, flight authorization, completeness assessment, or ED-318 conformity claim.

## 0.2.0

- Add a dependency-free KML to GeoJSON converter and CLI.
- Preserve placemark names, descriptions, IDs, and simple ExtendedData values.

## 0.1.0

- Initial dependency-free GeoJSON structural validator.
- Python library API and JSON-reporting command-line interface.
- Unit tests and GitHub Actions workflow for Python 3.10–3.13.
