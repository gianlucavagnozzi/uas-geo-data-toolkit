# UAS Geo Data Toolkit

A small, dependency-free Python command-line tool and library for checking common GeoJSON structure and coordinate errors in UAS data workflows. It runs locally and emits a machine-readable JSON report.

**Status:** early development (0.1.0). This project is not an ED-318 implementation and makes no claim of ED-318 conformity.

## Requirements

- Python 3.10–3.13
- No runtime dependencies

## Install and use

\`\`\`sh
python -m pip install .
uas-geo-validate flight-area.geojson
\`\`\`

The command prints a JSON report. Exit codes: \`0\` means no errors, \`1\` means invalid GeoJSON, and \`2\` means the report could not be written. Warnings do not make a document invalid.

\`\`\`sh
uas-geo-validate flight-area.geojson --report report.json
cat flight-area.geojson | uas-geo-validate -
\`\`\`

The library API is also available:

\`\`\`python
from uas_geo_data_toolkit import validate_file

report = validate_file("flight-area.geojson")
print(report.valid, report.to_json())
\`\`\`

## What is checked

- Top-level GeoJSON type, feature collections, features, and all seven geometry types.
- Required arrays and nested feature structure.
- Positions with at least longitude and latitude, finite numeric values, and longitude/latitude bounds.
- Minimum line and ring lengths, closed polygon rings, and 2D/3D bounding boxes.
- Feature property types and optional feature identifiers.

This is a structural and coordinate sanity checker. It does not check every RFC 7946 semantic rule, topology, coordinate reference systems outside WGS 84, UAS operational constraints, or aviation regulations. Review the report and the source data before operational use.

## Development

\`\`\`sh
python -m pip install -e .
python -m unittest discover -s tests -v
\`\`\`

GitHub Actions runs the test suite on Python 3.10–3.13. Contributions and bug reports are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
