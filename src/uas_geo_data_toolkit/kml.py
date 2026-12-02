"""Convert a supported subset of KML to GeoJSON without runtime dependencies."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from .validator import validate_data

_KML_NAMESPACES = {
    None,
    "http://www.opengis.net/kml/2.2",
    "http://earth.google.com/kml/2.0",
    "http://earth.google.com/kml/2.1",
    "http://earth.google.com/kml/2.2",
}
_GEOMETRY_TAGS = {"Point", "LineString", "Polygon", "MultiGeometry"}
_UNSUPPORTED_GEOMETRY_TAGS = {"LinearRing", "Model", "MultiTrack", "Track"}


class KMLConversionError(ValueError):
    """Raised when input KML is malformed or contains unsupported geometry."""


def _name(element: ET.Element) -> str:
    tag = element.tag
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _namespace(element: ET.Element) -> str | None:
    if element.tag.startswith("{"):
        return element.tag[1:].split("}", 1)[0]
    return None


def _direct(parent: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in list(parent) if _name(child) == name]


def _text(parent: ET.Element, name: str) -> str | None:
    for child in _direct(parent, name):
        value = "".join(child.itertext()).strip()
        if value:
            return value
    return None


def _coordinates(parent: ET.Element) -> list[list[float]]:
    elements = [element for element in parent.iter() if _name(element) == "coordinates"]
    if not elements:
        raise KMLConversionError("geometry is missing a coordinates element")
    raw = " ".join("".join(element.itertext()) for element in elements).strip()
    positions: list[list[float]] = []
    for index, token in enumerate(raw.split()):
        parts = token.split(",")
        if len(parts) not in (2, 3) or any(part.strip() == "" for part in parts):
            raise KMLConversionError(f"coordinate {index} must contain longitude, latitude, and optional altitude")
        try:
            positions.append([float(part) for part in parts])
        except ValueError as exc:
            raise KMLConversionError(f"coordinate {index} contains a non-numeric value") from exc
    if not positions:
        raise KMLConversionError("coordinates element is empty")
    return positions


def _ring(boundary: ET.Element) -> list[list[float]]:
    rings = [element for element in boundary.iter() if _name(element) == "LinearRing"]
    if not rings:
        raise KMLConversionError("polygon boundary is missing a LinearRing")
    return _coordinates(rings[0])


def _geometry(element: ET.Element) -> dict[str, Any]:
    kind = _name(element)
    if kind == "Point":
        positions = _coordinates(element)
        if len(positions) != 1:
            raise KMLConversionError("Point must contain exactly one coordinate")
        return {"type": "Point", "coordinates": positions[0]}
    if kind == "LineString":
        return {"type": "LineString", "coordinates": _coordinates(element)}
    if kind == "Polygon":
        outer = _direct(element, "outerBoundaryIs")
        if len(outer) != 1:
            raise KMLConversionError("Polygon must contain exactly one outerBoundaryIs ring")
        rings = [_ring(outer[0])]
        rings.extend(_ring(boundary) for boundary in _direct(element, "innerBoundaryIs"))
        return {"type": "Polygon", "coordinates": rings}
    if kind == "MultiGeometry":
        children = [child for child in list(element) if _name(child) in _GEOMETRY_TAGS]
        unsupported = [child for child in list(element) if _name(child) in _UNSUPPORTED_GEOMETRY_TAGS]
        if unsupported:
            raise KMLConversionError(f"unsupported KML geometry: {_name(unsupported[0])}")
        if not children:
            raise KMLConversionError("MultiGeometry contains no supported geometries")
        return _combine([_geometry(child) for child in children])
    raise KMLConversionError(f"unsupported KML geometry: {kind}")


def _combine(geometries: list[dict[str, Any]]) -> dict[str, Any]:
    kinds = {item["type"] for item in geometries}
    if len(kinds) == 1:
        only_kind = next(iter(kinds))
        if only_kind == "Point":
            return {"type": "MultiPoint", "coordinates": [item["coordinates"] for item in geometries]}
        if only_kind == "LineString":
            return {"type": "MultiLineString", "coordinates": [item["coordinates"] for item in geometries]}
        if only_kind == "Polygon":
            return {"type": "MultiPolygon", "coordinates": [item["coordinates"] for item in geometries]}
    return {"type": "GeometryCollection", "geometries": geometries}


def _feature(placemark: ET.Element) -> dict[str, Any]:
    properties: dict[str, Any] = {}
    name = _text(placemark, "name")
    description = _text(placemark, "description")
    if name is not None:
        properties["name"] = name
    if description is not None:
        properties["description"] = description

    extended: dict[str, str] = {}
    for element in placemark.iter():
        kind = _name(element)
        if kind == "Data" and element.get("name"):
            value = _text(element, "value")
            if value is not None:
                key = element.get("name", "")
                if key in properties or key in extended:
                    raise KMLConversionError(f"duplicate or reserved ExtendedData field: {key}")
                extended[key] = value
        elif kind == "SimpleData" and element.get("name"):
            value = "".join(element.itertext()).strip()
            if value:
                key = element.get("name", "")
                if key in properties or key in extended:
                    raise KMLConversionError(f"duplicate or reserved ExtendedData field: {key}")
                extended[key] = value
    properties.update(extended)

    geometry_elements = [child for child in list(placemark) if _name(child) in _GEOMETRY_TAGS]
    if len(geometry_elements) > 1:
        geometry = _combine([_geometry(item) for item in geometry_elements])
    elif geometry_elements:
        geometry = _geometry(geometry_elements[0])
    else:
        unsupported = [child for child in list(placemark) if _name(child) in _UNSUPPORTED_GEOMETRY_TAGS]
        if unsupported:
            raise KMLConversionError(f"unsupported KML geometry: {_name(unsupported[0])}")
        geometry = None

    feature: dict[str, Any] = {"type": "Feature", "geometry": geometry, "properties": properties}
    placemark_id = placemark.get("id")
    if placemark_id is not None:
        feature["id"] = placemark_id
    return feature


def kml_to_geojson(source: str | bytes) -> dict[str, Any]:
    """Convert supported KML Placemarks to a GeoJSON FeatureCollection.

    KML folders and presentation metadata are flattened or omitted. Coordinates
    are not reprojected. DTDs and entity declarations are rejected.
    """
    if isinstance(source, str):
        raw = source.encode("utf-8")
    elif isinstance(source, bytes):
        raw = source
    else:
        raise TypeError("source must be str or bytes")

    xml_probe = raw.replace(b"\x00", b"").upper()
    if re.search(br"<!\s*(DOCTYPE|ENTITY)\b", xml_probe):
        raise KMLConversionError("DOCTYPE and entity declarations are not supported")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise KMLConversionError(f"invalid XML: {exc}") from exc

    if _name(root) != "kml":
        raise KMLConversionError("root element must be KML")
    if _namespace(root) not in _KML_NAMESPACES:
        raise KMLConversionError("unsupported KML namespace")

    placemarks = [element for element in root.iter() if _name(element) == "Placemark"]
    if not placemarks:
        raise KMLConversionError("document contains no Placemark elements")

    result = {"type": "FeatureCollection", "features": [_feature(item) for item in placemarks]}
    report = validate_data(result)
    errors = [issue for issue in report.issues if issue.severity == "error"]
    if errors:
        details = "; ".join(f"{issue.path}: {issue.message}" for issue in errors)
        raise KMLConversionError(f"converted coordinates are not valid GeoJSON: {details}")
    return result
