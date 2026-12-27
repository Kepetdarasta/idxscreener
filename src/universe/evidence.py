"""Validate issuer-specific evidence before changing universe classifications.

No network or database access. Evidence must be explicit, attributable and dated.
"""
from __future__ import annotations

from datetime import date
from typing import Any

VALID_CLASSES = {
    "ORDINARY_SHARE", "PREFERRED_SHARE", "NON_SHARE", "UNKNOWN"
}
VALID_LISTING = {"ACTIVE_LISTED", "DELISTED", "UNKNOWN"}
VALID_TRADING = {"TRADING", "SUSPENDED", "UNKNOWN"}


def _validate_evidence(evidence: Any, field: str) -> None:
    if not isinstance(evidence, dict):
        raise ValueError(f"{field} evidence must be an object")
    required = ("publisher", "source_url", "document_title", "retrieved_on",
                "effective_date", "reference", "reviewer")
    for key in required:
        if not str(evidence.get(key) or "").strip():
            raise ValueError(f"{field} evidence missing {key}")
    if not str(evidence["source_url"]).startswith("https://"):
        raise ValueError(f"{field} evidence source_url must use HTTPS")
    try:
        date.fromisoformat(str(evidence["retrieved_on"]))
        date.fromisoformat(str(evidence["effective_date"]))
    except ValueError:
        raise ValueError(f"{field} evidence dates must use YYYY-MM-DD") from None


def validate_security_evidence_record(record: dict[str, Any]) -> dict[str, Any]:
    """Validate a single security's class/listing/trading evidence independently."""
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    code = str(record.get("stock_code") or "").strip().upper()
    if not code:
        raise ValueError("stock_code is required")

    instrument_class = record.get("instrument_class", "UNKNOWN")
    listing_status = record.get("listing_status", "UNKNOWN")
    trading_status = record.get("trading_status", "UNKNOWN")
    if instrument_class not in VALID_CLASSES:
        raise ValueError("invalid instrument_class")
    if listing_status not in VALID_LISTING:
        raise ValueError("invalid listing_status")
    if trading_status not in VALID_TRADING:
        raise ValueError("invalid trading_status")

    class_evidence = record.get("class_evidence")
    listing_evidence = record.get("listing_evidence")
    trading_evidence = record.get("trading_evidence")
    if instrument_class in {"ORDINARY_SHARE", "PREFERRED_SHARE", "NON_SHARE"}:
        _validate_evidence(class_evidence, "class")
        if not str(class_evidence.get("security_identifier") or "").strip():
            raise ValueError("class evidence missing security_identifier")
    if listing_status in {"ACTIVE_LISTED", "DELISTED"}:
        _validate_evidence(listing_evidence, "listing")
    if trading_status != "UNKNOWN":
        _validate_evidence(trading_evidence, "trading")
    elif trading_evidence is not None:
        _validate_evidence(trading_evidence, "trading")

    class_verified = instrument_class != "UNKNOWN" and class_evidence is not None
    listing_verified = listing_status != "UNKNOWN" and listing_evidence is not None
    trading_verified = trading_status != "UNKNOWN" and trading_evidence is not None

    return {
        "stock_code": code,
        "stock_name": str(record.get("stock_name") or "").strip(),
        "listing_board": str(record.get("listing_board") or "").strip() or None,
        "instrument_class": instrument_class,
        "instrument_class_verified": class_verified,
        # Canonical fields consumed by the ordinary-share admission gate.
        "instrument_type": instrument_class if class_verified else None,
        "instrument_type_status": (
            "ORDINARY_SHARE_VERIFIED"
            if class_verified and instrument_class == "ORDINARY_SHARE"
            else "PREFERRED_SHARE_VERIFIED"
            if class_verified and instrument_class == "PREFERRED_SHARE"
            else "NON_SHARE_VERIFIED"
            if class_verified and instrument_class == "NON_SHARE"
            else "REVIEW_REQUIRED"
        ),
        "ordinary_share_verified": class_verified and instrument_class == "ORDINARY_SHARE",
        "listing_status": listing_status,
        "listing_status_verified": listing_verified,
        "trading_status": trading_status,
        "trading_status_verified": trading_verified,
        "class_evidence": class_evidence,
        "listing_evidence": listing_evidence,
        "trading_evidence": trading_evidence,
    }
