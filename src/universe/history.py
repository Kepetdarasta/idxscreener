"""Deterministic, append-ready change-history entries for IDX universe snapshots.

This module creates an in-memory audit record only. Persistence is intentionally
left to a separately reviewed storage adapter.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from src.universe.diff import diff_universe_snapshots


HISTORY_SCHEMA_VERSION = 1


def _canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def build_change_history_entry(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> dict[str, Any]:
    """Create a tamper-evident history entry from two validated snapshots."""
    diff = diff_universe_snapshots(previous, current)
    body = {
        "schema_version": HISTORY_SCHEMA_VERSION,
        "previous_snapshot_sha256": previous["records_sha256"],
        "current_snapshot_sha256": current["records_sha256"],
        "previous_retrieved_at": previous["source_retrieved_at"],
        "current_retrieved_at": current["source_retrieved_at"],
        "source_url": current["source_url"],
        "record_count_before": diff["previous_record_count"],
        "record_count_after": diff["current_record_count"],
        "added": diff["added"],
        "removed": diff["removed"],
        "changed": diff["changed"],
        "unchanged_count": diff["unchanged_count"],
    }
    return {
        **body,
        "event_sha256": hashlib.sha256(_canonical_json(body)).hexdigest(),
    }


def serialize_change_history_entry(entry: dict[str, Any]) -> str:
    """Validate the event checksum and return stable, readable JSON."""
    if not isinstance(entry, dict):
        raise ValueError("history entry must be an object")
    required = {
        "schema_version", "previous_snapshot_sha256", "current_snapshot_sha256",
        "previous_retrieved_at", "current_retrieved_at", "source_url",
        "record_count_before", "record_count_after", "added", "removed",
        "changed", "unchanged_count", "event_sha256",
    }
    if not required.issubset(entry):
        raise ValueError("history entry is missing required metadata")
    body = {key: value for key, value in entry.items() if key != "event_sha256"}
    expected = hashlib.sha256(_canonical_json(body)).hexdigest()
    if entry["event_sha256"] != expected:
        raise ValueError("history entry checksum does not match content")
    return json.dumps(entry, indent=2, ensure_ascii=False, sort_keys=True) + "\\n"
