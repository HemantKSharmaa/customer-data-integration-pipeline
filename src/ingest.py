"""CSV and JSON ingestion helpers with row-number tracking and SHA-256 hashing."""

from __future__ import annotations


import csv
import hashlib
import json
from pathlib import Path
from typing import Any


def compute_file_hash(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file for idempotent batch tracking."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_records(file_path: Path) -> tuple[str, list[tuple[int, dict[str, Any]]]]:
    """Load raw customer records from a CSV or JSON file.

    Returns:
        (source_type, [(source_row_num, raw_record_dict), ...])
    """
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        return "csv", _load_csv(file_path)
    if suffix == ".json":
        return "json", _load_json(file_path)
    raise ValueError(f"Unsupported file type '{suffix}'. Only .csv and .json are supported.")


def _load_csv(file_path: Path) -> list[tuple[int, dict[str, Any]]]:
    rows: list[tuple[int, dict[str, Any]]] = []
    with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"CSV file '{file_path.name}' is missing a header row.")
        # Header is line 1; first data row is row 2.
        for row_num, row in enumerate(reader, start=2):
            cleaned_keys = {
                (k.strip() if k else ""): (v.strip() if isinstance(v, str) else v)
                for k, v in row.items()
                if k is not None
            }
            rows.append((row_num, cleaned_keys))
    return rows


def _load_json(file_path: Path) -> list[tuple[int, dict[str, Any]]]:
    with file_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    if isinstance(payload, dict) and "customers" in payload:
        payload = payload["customers"]

    if not isinstance(payload, list):
        raise ValueError(
            f"JSON file '{file_path.name}' must contain a list of customer objects "
            "or an object with a 'customers' list."
        )

    rows: list[tuple[int, dict[str, Any]]] = []
    for idx, item in enumerate(payload, start=1):
        if not isinstance(item, dict):
            rows.append((idx, {"_invalid_entry": str(item)}))
        else:
            rows.append((idx, item))
    return rows
