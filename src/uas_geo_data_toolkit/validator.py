"""Small, dependency-free structural validator for GeoJSON data."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

__version__ = "0.2.0"


@dataclass(frozen=True)
class Issue:
    severity: str
    path: str
    message: str


@dataclass(frozen=True)
class ValidationReport:
    source: str
    valid: bool
    issue_count: int
    errors: int
    warnings: int
    issues: tuple[Issue, ...]

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["issues"] = [asdict(issue) for issue in self.issues]
        return data

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


class _Validator:
    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def error(self, path: str, message: str) -> None:
        self.issues.append(Issue("error", path, message))

    def warning(self, path: str, message: str) -> None:
        self.issues.append(Issue("warning", path, message))

    def check_bbox(self, obj: dict[str, Any], path: str) -> None:
        if "bbox" not in obj:
            return
        bbox = obj["bbox"]
        p = f"{path}.bbox"
        if not isinstance(bbox, list) or len(bbox) not in (4, 6):
            self.error(p, "bbox must be an array of 4 or 6 numbers")
            return
        if not all(_is_number(v) for v in bbox):
            self.error(p, "bbox values must be finite numbers")
            return
        half = len(bbox) // 2
        for i in range(half):
            if bbox[i] > bbox[i + half]:
                self.error(p, "each minimum bound must be less than or equal to its maximum")
                break

    def position(self, value: Any, path: str) -> None:
        if not isinstance(value, list) or len(value) < 2:
            self.error(path, "a position must be an array with at least longitude and latitude")
            return
        if not all(_is_number(v) for v in value):
            self.error(path, "position values must be finite numbers")
            return
        lon, lat = value[0], value[1]
        if not -180 <= lon <= 180:
            self.error(path, "longitude must be between -180 and 180")
        if not -90 <= lat <= 90:
            self.error(path, "latitude must be between -90 and 90")

    def positions(self, values: Any, path: str, minimum: int = 0) -> None:
        if not isinstance(values, list):
            self.error(path, "coordinates must be an array")
            return
        if len(values) < minimum:
            self.error(path, f"must contain at least {minimum} positions")
        for i, value in enumerate(values):
            self.position(value, f"{path}[{i}]")

    def ring(self, values: Any, path: str) -> None:
        if not isinstance(values, list):
            self.error(path, "a linear ring must be an array")
            return
        self.positions(values, path, minimum=4)
        if len(values) >= 2 and values[0] != values[-1]:
            self.error(path, "a linear ring must be closed (first and last positions must match)")

    def geometry(self, geometry: Any, path: str) -> None:
        if not isinstance(geometry, dict):
            self.error(path, "geometry must be an object")
            return
        kind = geometry.get("type")
        coordinates = geometry.get("coordinates")
        if kind == "GeometryCollection":
            items = geometry.get("geometries")
            if not isinstance(items, list):
                self.error(f"{path}.geometries", "geometries must be an array")
            else:
                for i, item in enumerate(items):
                    self.geometry(item, f"{path}.geometries[{i}]")
        elif kind == "Point":
            self.position(coordinates, f"{path}.coordinates")
        elif kind == "MultiPoint":
            self.positions(coordinates, f"{path}.coordinates")
        elif kind == "LineString":
            self.positions(coordinates, f"{path}.coordinates", minimum=2)
        elif kind == "MultiLineString":
            if not isinstance(coordinates, list):
                self.error(f"{path}.coordinates", "coordinates must be an array")
            else:
                for i, line in enumerate(coordinates):
                    self.positions(line, f"{path}.coordinates[{i}]", minimum=2)
        elif kind == "Polygon":
            if not isinstance(coordinates, list):
                self.error(f"{path}.coordinates", "coordinates must be an array of linear rings")
            else:
                if not coordinates:
                    self.error(f"{path}.coordinates", "a polygon must contain an exterior linear ring")
                for i, item in enumerate(coordinates):
                    self.ring(item, f"{path}.coordinates[{i}]")
        elif kind == "MultiPolygon":
            if not isinstance(coordinates, list):
                self.error(f"{path}.coordinates", "coordinates must be an array of polygons")
            else:
                for i, polygon in enumerate(coordinates):
                    if not isinstance(polygon, list):
                        self.error(f"{path}.coordinates[{i}]", "polygon must be an array of linear rings")
                    else:
                        if not polygon:
                            self.error(f"{path}.coordinates[{i}]", "a polygon must contain an exterior linear ring")
                        for j, item in enumerate(polygon):
                            self.ring(item, f"{path}.coordinates[{i}][{j}]")
        else:
            self.error(f"{path}.type", "type must be a supported GeoJSON geometry type")
        self.check_bbox(geometry, path)

    def geojson(self, data: Any) -> None:
        if not isinstance(data, dict):
            self.error("$", "GeoJSON document must be an object")
            return
        kind = data.get("type")
        if kind == "FeatureCollection":
            features = data.get("features")
            if not isinstance(features, list):
                self.error("$.features", "features must be an array")
            else:
                for i, feature in enumerate(features):
                    self.feature(feature, f"$.features[{i}]")
        elif kind == "Feature":
            self.feature(data, "$")
        elif kind in {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon", "GeometryCollection"}:
            self.geometry(data, "$")
        else:
            self.error("$.type", "type must be FeatureCollection, Feature, or a supported geometry type")
        self.check_bbox(data, "$")

    def feature(self, feature: Any, path: str) -> None:
        if not isinstance(feature, dict):
            self.error(path, "feature must be an object")
            return
        if feature.get("type") != "Feature":
            self.error(f"{path}.type", "type must be Feature")
        if "geometry" not in feature:
            self.error(f"{path}.geometry", "geometry member is required (it may be null)")
        geometry = feature.get("geometry")
        if geometry is not None:
            self.geometry(geometry, f"{path}.geometry")
        if "properties" not in feature:
            self.warning(f"{path}.properties", "properties member is missing; RFC 7946 expects an object or null")
        elif feature["properties"] is not None and not isinstance(feature["properties"], dict):
            self.error(f"{path}.properties", "properties must be an object or null")
        if "id" in feature and (
            not isinstance(feature["id"], str)
            and (isinstance(feature["id"], bool) or not _is_number(feature["id"]))
        ):
            self.error(f"{path}.id", "feature id must be a string or number")
        self.check_bbox(feature, path)


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value)


def validate_data(data: Any, *, source: str = "<memory>") -> ValidationReport:
    """Validate parsed GeoJSON and return errors and advisory warnings."""
    validator = _Validator()
    validator.geojson(data)
    errors = sum(issue.severity == "error" for issue in validator.issues)
    warnings = sum(issue.severity == "warning" for issue in validator.issues)
    return ValidationReport(source, errors == 0, len(validator.issues), errors, warnings, tuple(validator.issues))


def validate_file(path: str | Path) -> ValidationReport:
    """Read and validate a UTF-8 GeoJSON file, representing parse/I/O errors in the report."""
    file_path = Path(path)
    try:
        with file_path.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, UnicodeError) as exc:
        issue = Issue("error", "$", f"could not read file: {exc}")
    except json.JSONDecodeError as exc:
        issue = Issue("error", f"line {exc.lineno}, column {exc.colno}", f"invalid JSON: {exc.msg}")
    else:
        return validate_data(data, source=str(file_path))
    return ValidationReport(str(file_path), False, 1, 1, 0, (issue,))
