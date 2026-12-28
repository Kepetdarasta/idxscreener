"""Deterministic comparison of two validated IDX universe snapshots."""
from __future__ import annotations

from typing import Any

from src.universe.snapshot import serialize_directory_snapshot


_CHANGE_FIELDS = (
    "stock_name",
    "listing_date",
    "listed_shares",
    "listing_board",
    "issuer_security_flags",
    "issuer_type_label",
    "instrument_type",
    "instrument_type_status",
    "listing_status",
)


def _index_records(snapshot: dict[str, Any], label: str) -> dict[str, dict[str, Any]]:
    serialize_directory_snapshot(snapshot)  # validates required fields and checksum
    records = snapshot["records"]
    indexed: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError(f"{label} snapshot contains a non-object record")
        code = record.get("stock_code")
        if not isinstance(code, str) or not code.strip():
            raise ValueError(f"{label} snapshot contains a record without stock_code")
        key = code.strip().upper()
        if key in indexed:
            raise ValueError(f"{label} snapshot contains duplicate stock_code: {key}")
        indexed[key] = record
    return indexed


def diff_universe_snapshots(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> dict[str, Any]:
    """Compare validated snapshots; ticker changes remain add/remove, not guessed matches."""
    old = _index_records(previous, "previous")
    new = _index_records(current, "current")
    old_codes, new_codes = set(old), set(new)

    added = sorted(new_codes - old_codes)
    removed = sorted(old_codes - new_codes)
    changed: list[dict[str, Any]] = []
    for code in sorted(old_codes & new_codes):
        changes = {
            field: {"before": old[code].get(field), "after": new[code].get(field)}
            for field in _CHANGE_FIELDS
            if old[code].get(field) != new[code].get(field)
        }
        if changes:
            changed.append({"stock_code": code, "changes": changes})

    return {
        "previous_snapshot_sha256": previous["records_sha256"],
        "current_snapshot_sha256": current["records_sha256"],
        "previous_record_count": len(old),
        "current_record_count": len(new),
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": len(old_codes & new_codes) - len(changed),
        "note": (
            "Ticker changes are reported as removed and added unless a verified "
            "stable issuer identifier is available. No identity matching is inferred."
        ),
    }
