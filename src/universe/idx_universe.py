"""Fail-closed parser for the IDX listed-company directory.

This module deliberately does not fetch remote data or infer security type.
The IDX endpoint/response contract must be verified before a network adapter is
added. All parsed rows remain REVIEW_REQUIRED until ordinary-share status is
supported by an authoritative field/source.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


_CODE_KEYS = ("KodeEmiten", "kodeEmiten", "Kode", "kode", "code", "ticker")
_NAME_KEYS = ("NamaEmiten", "namaEmiten", "NamaPerusahaan", "namaPerusahaan", "Nama", "nama", "name")
_DATE_KEYS = ("TanggalPencatatan", "tanggalPencatatan", "TanggalListing", "listingDate")
_SHARES_KEYS = ("JumlahSaham", "jumlahSaham", "Saham", "shares")
_BOARD_KEYS = ("PapanPencatatan", "papanPencatatan", "Papan", "board")


def _first(row: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def extract_directory_rows(payload: Any) -> list[dict[str, Any]]:
    """Extract a row list from a list or a small set of common API envelopes."""
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = None
        for key in ("data", "Data", "aaData", "results", "Results"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                rows = candidate
                break
        if rows is None:
            raise ValueError("Unsupported IDX directory response envelope")
        if "recordsTotal" in payload:
            try:
                expected_count = int(payload["recordsTotal"])
            except (TypeError, ValueError):
                raise ValueError("IDX recordsTotal must be an integer") from None
            if expected_count != len(rows):
                raise ValueError(
                    f"IDX recordsTotal mismatch: expected {expected_count}, received {len(rows)}"
                )
    else:
        raise ValueError("IDX directory payload must be a list or object envelope")

    if not rows:
        raise ValueError("IDX directory response is empty")
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError("Every IDX directory row must be an object")
    return rows


def normalize_directory(payload: Any, *, retrieved_at: datetime | None = None) -> list[dict[str, Any]]:
    """Normalize directory metadata; never classify a row as ordinary shares."""
    rows = extract_directory_rows(payload)
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()

    for index, row in enumerate(rows):
        raw_code = _first(row, _CODE_KEYS)
        raw_name = _first(row, _NAME_KEYS)
        if raw_code is None or raw_name is None:
            raise ValueError(f"IDX directory row {index} is missing code or company name")

        code = str(raw_code).strip().upper()
        if code in seen:
            raise ValueError(f"Duplicate IDX issuer code: {code}")
        seen.add(code)

        shares = _first(row, _SHARES_KEYS)
        normalized.append({
            "stock_code": code,
            "stock_name": str(raw_name).strip(),
            "listing_date": _first(row, _DATE_KEYS),
            "listed_shares": shares,
            "listing_board": _first(row, _BOARD_KEYS),
            "instrument_type": None,
            "instrument_type_status": "REVIEW_REQUIRED",
            "listing_status": "UNVERIFIED",
            "price_data_status": "NOT_CHECKED",
        })

    timestamp = retrieved_at or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")
    stamp = timestamp.astimezone(timezone.utc).isoformat()
    for record in normalized:
        record["source_retrieved_at"] = stamp
    return normalized
