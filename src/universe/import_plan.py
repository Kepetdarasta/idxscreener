"""Build a reviewable, read-only import plan for verified ordinary shares.

This module never connects to a database and never executes SQL. Its output is
a deterministic set of rows that a separately approved staging writer may use.
"""
from __future__ import annotations

from typing import Any

from src.universe.eligibility import build_verified_ordinary_allowlist
from src.universe.evidence import validate_security_evidence_record

_BOARD_MAP = {
    "UTAMA": "MAIN",
    "PENGEMBANGAN": "DEVELOPMENT",
    "EKONOMI BARU": "NEW_ECONOMY",
    "AKSELERASI": "ACCELERATION",
}
_SPECIAL_MONITORING_LABELS = {"PEMANTAUAN KHUSUS"}


def _board_fields(value: Any) -> tuple[str | None, bool]:
    raw = str(value or "").strip().upper()
    if not raw:
        return None, False
    if raw in _SPECIAL_MONITORING_LABELS:
        # Special Monitoring is a trading status/board treatment, not a listing board.
        return None, True
    if raw not in _BOARD_MAP:
        raise ValueError(f"unsupported IDX listing board: {value!r}")
    return _BOARD_MAP[raw], False


def build_stocks_import_plan(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Return only verified active-listed ordinary shares as proposed stocks rows."""
    # Always validate provenance here; callers cannot promote a record by
    # supplying pre-filled *_verified booleans without the underlying evidence.
    normalized = []
    for row in records:
        validated = validate_security_evidence_record(row)
        normalized.append(validated)
    gate = build_verified_ordinary_allowlist(normalized)
    by_code = {row["stock_code"]: row for row in normalized}
    rows: list[dict[str, Any]] = []

    for code in gate["eligible_stock_codes"]:
        source = by_code[code]
        name = str(source.get("stock_name") or "").strip()
        if not name:
            raise ValueError(f"{code}: verified security is missing stock_name")
        board, special_monitoring = _board_fields(source.get("listing_board"))
        listing_evidence = source.get("listing_evidence") or {}
        rows.append({
            "stock_code": code,
            "stock_name": name,
            "board": board,
            "is_active": True,
            "instrument_type": "ORDINARY_SHARE",
            "instrument_type_verified": True,
            "listing_status": "ACTIVE_LISTED",
            "listing_source_url": listing_evidence.get("source_url"),
            "listing_snapshot_date": listing_evidence.get("effective_date"),
            "trading_status": source.get("trading_status", "UNKNOWN"),
            "special_monitoring_status": special_monitoring,
        })

    return {
        "operation": "PROPOSED_UPSERT_ONLY",
        "database_write_performed": False,
        "candidate_count": gate["candidate_count"],
        "approved_row_count": len(rows),
        "excluded_count": gate["excluded_count"],
        "rows": rows,
        "suspended_master_members": gate["suspended_master_members"],
        "policy": (
            "Only explicitly verified ORDINARY_SHARE plus independently verified "
            "ACTIVE_LISTED records are proposed. SUSPENDED does not remove a listed "
            "ordinary share from master membership. Daily screening eligibility "
            "remains separate and follows exact-date positive-volume Policy A."
        ),
    }
