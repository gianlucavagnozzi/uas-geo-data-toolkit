"""UAS Geo Data Toolkit: dependency-free GeoJSON validation."""

from .validator import Issue, ValidationReport, validate_data, validate_file

__version__ = "0.1.0"

__all__ = ["Issue", "ValidationReport", "validate_data", "validate_file", "__version__"]
