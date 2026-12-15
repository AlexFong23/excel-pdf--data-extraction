"""Extraction of the exporter data from USMCA certificates in Excel (full templates).

Usage:
    from exporter import extract_exporter
    result = extract_exporter("path/to/file.xlsx")
"""
from exporter.extractor import extract_exporter

__all__ = ["extract_exporter"]
