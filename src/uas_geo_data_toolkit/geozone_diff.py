"""Compare two GeoJSON FeatureCollections as versioned geozone snapshots.

This module provides structural change reporting only. It does not interpret
aviation rules, assess whether a zone is active, or establish ED-318 conformity.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from .validator import validate_data


class GeoZoneDiffError(ValueError):
    """Raised when snapshots cannot be compared safely."""


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise GeoZoneDiffError(f"snapshot contains a value that cannot be represented as JSON: {exc}") from exc


def _pointer_part(value: Any) -> str:
    return str(value).replace("~", "~0").replace("/", "~1")


def _changed_paths(before: Any, after: Any, path: str = "") -> list[str]:
    if isinstance(before, Mapping) and isinstance(after, Mapping):
        changes: list[str] = []
        for key in sorted(set(before) | set(after), key=str):
            child = f"{path}/{_pointer_part(key)}"
            if key not in before or key not in after:
                changes.append(child)
            else:
                changes.extend(_changed_paths(before[key], after[key], child))
        return changes
    if isinstance(before, list) and isinstance(after, list):
        changes = []
        for index in range(max(len(before), len(after))):
            child = f"{path}/{index}"
            if index >= len(before) or index >= len(after):
                changes.append(child)
            else:
                changes.extend(_changed_paths(before[index], after[index], child))
        return changes
    return [] if _canonical(before) == _canonical(after) else [path or "/"]


def _feature_index(data: Any, label: str, id_property: str | None) -> dict[str, dict[str, Any]]:
    report = validate_data(data, source=label)
    if not report.valid:
        reasons = "; ".join(f"{issue.path}: {issue.message}" for issue in report.issues if issue.severity == "error")
        raise GeoZoneDiffError(f"{label} is not valid GeoJSON: {reasons}")
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise GeoZoneDiffError(f"{label} must be a GeoJSON FeatureCollection")

    indexed: dict[str, dict[str, Any]] = {}
    for position, feature in enumerate(data["features"]):
        identifier = feature.get("id")
        if identifier is None and id_property:
            properties = feature.get("properties")
            if isinstance(properties, dict):
                identifier = properties.get(id_property)
        if not isinstance(identifier, (str, int, float)) or isinstance(identifier, bool):
            field = f"properties.{id_property}" if id_property else "Feature.id"
            raise GeoZoneDiffError(f"{label} feature at index {position} needs a string or numeric {field}")
        # Preserve type so numeric 7 and string "7" never collide.
        key = _canonical([type(identifier).__name__, identifier])
        if key in indexed:
            raise GeoZoneDiffError(f"{label} contains duplicate feature identifier {identifier!r}")
        indexed[key] = feature
    return indexed


def _read_snapshot(path: str | Path, id_property: str | None) -> tuple[dict[str, Any], bytes]:
    location = Path(path)
    try:
        raw = location.read_bytes()
        data = json.loads(raw)
    except OSError as exc:
        raise GeoZoneDiffError(f"could not read {location}: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GeoZoneDiffError(f"could not parse {location} as UTF-8 JSON: {exc}") from exc
    return data, raw


def _snapshot_info(path: str | Path, raw: bytes, source: str | None, data: dict[str, Any], id_property: str | None) -> dict[str, Any]:
    return {
        "label": source or str(path),
        "file": str(path),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "feature_count": len(data["features"]),
        "id_property": id_property or "Feature.id",
    }


def compare_files(
    before_path: str | Path,
    after_path: str | Path,
    *,
    before_source: str | None = None,
    after_source: str | None = None,
    id_property: str | None = None,
) -> dict[str, Any]:
    """Compare valid FeatureCollection snapshots by stable feature identifier."""
    if id_property is not None and (not id_property or "." in id_property or "/" in id_property):
        raise GeoZoneDiffError("id_property must be a single non-empty property name")
    before, before_raw = _read_snapshot(before_path, id_property)
    after, after_raw = _read_snapshot(after_path, id_property)
    old = _feature_index(before, str(before_path), id_property)
    new = _feature_index(after, str(after_path), id_property)

    def display_id(feature: dict[str, Any]) -> Any:
        if feature.get("id") is not None:
            return feature["id"]
        return feature["properties"][id_property]  # validated while indexing

    added = [new[key] for key in sorted(new.keys() - old.keys())]
    removed = [old[key] for key in sorted(old.keys() - new.keys())]
    changed: list[dict[str, Any]] = []
    unchanged_count = 0
    for key in sorted(old.keys() & new.keys()):
        paths = _changed_paths(old[key], new[key])
        if paths:
            changed.append({"id": display_id(new[key]), "changed_paths": paths})
        else:
            unchanged_count += 1

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "comparison": {
            "before": _snapshot_info(before_path, before_raw, before_source, before, id_property),
            "after": _snapshot_info(after_path, after_raw, after_source, after, id_property),
        },
        "summary": {
            "added": len(added),
            "removed": len(removed),
            "changed": len(changed),
            "unchanged": unchanged_count,
        },
        "added": [{"id": display_id(feature)} for feature in added],
        "removed": [{"id": display_id(feature)} for feature in removed],
        "changed": changed,
        "limitations": [
            "Structural GeoJSON comparison only; values are not interpreted as aviation rules.",
            "No assessment of zone applicability, operational permission, or safety is performed.",
            "This report does not establish ED-318 conformity or official-source completeness.",
        ],
    }


__all__ = ["GeoZoneDiffError", "compare_files"]
