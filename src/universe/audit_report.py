"""Non-destructive audit summaries for a normalized IDX universe snapshot."""
from __future__ import annotations

from collections import Counter
from typing import Any


_FLAG_NAMES = ("share", "etf", "eba", "spei", "bond")


def _label(value: Any) -> str:
    if value is None or not str(value).strip():
        return "UNKNOWN"
    return str(value).strip()


def build_universe_audit_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize source metadata without inferring instrument eligibility."""
    if not isinstance(records, list) or not records:
        raise ValueError("records must be a non-empty list")
    if any(not isinstance(record, dict) for record in records):
        raise ValueError("every record must be an object")

    instrument_status = Counter(_label(r.get("instrument_type_status")) for r in records)
    listing_status = Counter(_label(r.get("listing_status")) for r in records)
    board_counts = Counter(_label(r.get("listing_board")) for r in records)

    flags: dict[str, dict[str, int]] = {}
    for flag in _FLAG_NAMES:
        counts = Counter()
        for record in records:
            raw_flags = record.get("issuer_security_flags")
            value = raw_flags.get(flag) if isinstance(raw_flags, dict) else None
            if value is True:
                counts["true"] += 1
            elif value is False:
                counts["false"] += 1
            else:
                counts["unknown"] += 1
        flags[flag] = {
            "true": counts["true"],
            "false": counts["false"],
            "unknown": counts["unknown"],
        }

    return {
        "record_count": len(records),
        "instrument_type_counts": dict(sorted(instrument_status.items())),
        "listing_status_counts": dict(sorted(listing_status.items())),
        "listing_board_counts": dict(sorted(board_counts.items())),
        "issuer_security_flag_counts": flags,
        "ordinary_share_verified_count": sum(
            1 for r in records if r.get("instrument_type") == "ORDINARY_SHARE"
            and r.get("instrument_type_status") == "VERIFIED"
        ),
        "review_required_count": sum(
            1 for r in records if r.get("instrument_type_status") == "REVIEW_REQUIRED"
        ),
        "note": (
            "This report summarizes supplied metadata only. It does not infer "
            "ordinary-share status, listing status, or daily price-data eligibility."
        ),
    }
