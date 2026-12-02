"""Command-line interface for the GeoJSON validator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .kml import KMLConversionError, kml_to_geojson
from .geozone_diff import GeoZoneDiffError, compare_files
from .validator import validate_data, validate_file


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uas-geo-validate",
        description="Validate basic GeoJSON structure and coordinate ranges.",
    )
    parser.add_argument("input", help="GeoJSON file to validate, or - to read JSON from standard input")
    parser.add_argument("--report", "-o", help="write the JSON report to this path (also print it to stdout)")
    parser.add_argument("--compact", action="store_true", help="emit compact JSON")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.input == "-":
        try:
            data = json.load(sys.stdin)
        except json.JSONDecodeError as exc:
            report = validate_data(None, source="<stdin>")
            report_dict = report.to_dict()
            report_dict["issues"] = [{"severity": "error", "path": f"line {exc.lineno}, column {exc.colno}", "message": f"invalid JSON: {exc.msg}"}]
            report_dict.update(valid=False, issue_count=1, errors=1, warnings=0)
            rendered = json.dumps(report_dict, indent=None if args.compact else 2, ensure_ascii=False)
            if args.report:
                try:
                    Path(args.report).write_text(rendered + "\n", encoding="utf-8")
                except OSError as write_error:
                    print(f"could not write report: {write_error}", file=sys.stderr)
                    return 2
            print(rendered)
            return 1
        report = validate_data(data, source="<stdin>")
    else:
        report = validate_file(args.input)
    rendered = json.dumps(report.to_dict(), indent=None if args.compact else 2, ensure_ascii=False)
    if args.report:
        try:
            Path(args.report).write_text(rendered + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"could not write report: {exc}", file=sys.stderr)
            return 2
    print(rendered)
    return 0 if report.valid else 1


def kml_main(argv: Sequence[str] | None = None) -> int:
    """Convert a KML file or standard input to a GeoJSON FeatureCollection."""
    parser = argparse.ArgumentParser(
        prog="uas-kml-to-geojson",
        description="Convert supported KML Placemarks to a GeoJSON FeatureCollection.",
    )
    parser.add_argument("input", help="KML file to convert, or - to read from standard input")
    parser.add_argument("--output", "-o", help="write GeoJSON to this path (default: standard output)")
    parser.add_argument("--compact", action="store_true", help="emit compact JSON")
    args = parser.parse_args(argv)

    try:
        source = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
    except OSError as exc:
        print(f"could not read input: {exc}", file=sys.stderr)
        return 2
    try:
        converted = kml_to_geojson(source)
    except KMLConversionError as exc:
        print(f"conversion failed: {exc}", file=sys.stderr)
        return 1

    rendered = json.dumps(converted, indent=None if args.compact else 2, ensure_ascii=False) + "\n"
    if args.output:
        try:
            Path(args.output).write_text(rendered, encoding="utf-8")
        except OSError as exc:
            print(f"could not write output: {exc}", file=sys.stderr)
            return 2
    else:
        print(rendered, end="")
    return 0


def geozone_diff_main(argv: Sequence[str] | None = None) -> int:
    """Compare two GeoJSON geozone snapshots and report changes as JSON."""
    parser = argparse.ArgumentParser(
        prog="uas-geozone-diff",
        description="Compare two GeoJSON FeatureCollection snapshots by stable feature ID.",
    )
    parser.add_argument("before", help="earlier GeoJSON FeatureCollection snapshot")
    parser.add_argument("after", help="later GeoJSON FeatureCollection snapshot")
    parser.add_argument("--id-property", help="use this feature property when Feature.id is absent")
    parser.add_argument("--before-source", help="label for the earlier snapshot's source")
    parser.add_argument("--after-source", help="label for the later snapshot's source")
    parser.add_argument("--report", "-o", help="write report to this path (also print it to stdout)")
    parser.add_argument("--compact", action="store_true", help="emit compact JSON")
    args = parser.parse_args(argv)

    try:
        report = compare_files(
            args.before,
            args.after,
            before_source=args.before_source,
            after_source=args.after_source,
            id_property=args.id_property,
        )
    except GeoZoneDiffError as exc:
        print(f"comparison failed: {exc}", file=sys.stderr)
        return 1

    rendered = json.dumps(report, indent=None if args.compact else 2, ensure_ascii=False) + "\n"
    if args.report:
        try:
            Path(args.report).write_text(rendered, encoding="utf-8")
        except OSError as exc:
            print(f"could not write report: {exc}", file=sys.stderr)
            return 2
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
