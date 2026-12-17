"""Deterministic, auditable snapshots for normalized IDX directory metadata.

This module does not fetch data, classify instruments, or persist to a database.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any


SNAPSHOT_SCHEMA_VERSION = 1


def build_directory_snapshot(
    records: list[dict[str, Any]],
    *,
    source_url: str,
    retrieved_at: datetime,
) -> dict[str, Any]:
    """Build a stable snapshot envelope and checksum for normalized records."""
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list")
    if not source_url or not source_url.strip():
        raise ValueError("source_url is required")
    if retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")

    canonical_records = json.dumps(
        records, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    checksum = hashlib.sha256(canonical_records).hexdigest()

    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "source_url": source_url.strip(),
        "source_retrieved_at": retrieved_at.isoformat(),
        "record_count": len(records),
        "records_sha256": checksum,
        "records": records,
    }


def serialize_directory_snapshot(snapshot: dict[str, Any]) -> str:
    """Serialize a snapshot as stable, human-readable UTF-8 JSON."""
    required = {
        "schema_version", "source_url", "source_retrieved_at",
        "record_count", "records_sha256", "records",
    }
    if not isinstance(snapshot, dict) or not required.issubset(snapshot):
        raise ValueError("snapshot is missing required metadata")
    if snapshot["record_count"] != len(snapshot["records"]):
        raise ValueError("snapshot record_count does not match records")
    canonical_records = json.dumps(
        snapshot["records"], sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    if hashlib.sha256(canonical_records).hexdigest() != snapshot["records_sha256"]:
        raise ValueError("snapshot checksum does not match records")
    return json.dumps(snapshot, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
