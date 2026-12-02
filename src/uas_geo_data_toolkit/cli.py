"""Command-line interface for the GeoJSON validator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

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
                Path(args.report).write_text(rendered + "\n", encoding="utf-8")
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


if __name__ == "__main__":
    raise SystemExit(main())
