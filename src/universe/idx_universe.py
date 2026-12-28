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
_NAME_KEYS = ("NamaEmiten", "namaEmiten", "NamaPerusahaan", "namaPerusahaan", "Nama Perusahaan", "Nama", "nama", "name")
_DATE_KEYS = ("TanggalPencatatan", "tanggalPencatatan", "Tanggal Pencatatan", "TanggalListing", "listingDate")
_SHARES_KEYS = ("JumlahSaham", "jumlahSaham", "Saham", "shares")
_BOARD_KEYS = ("PapanPencatatan", "papanPencatatan", "Papan Pencatatan", "Papan", "board")
_SECURITY_FLAG_KEYS = {
    "share": "EfekEmiten_Saham",
    "etf": "EfekEmiten_ETF",
    "eba": "EfekEmiten_EBA",
    "spei": "EfekEmiten_SPEI",
    "bond": "EfekEmiten_Obligasi",
}


def _first(row: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def _optional_bool(row: dict[str, Any], key: str) -> bool | None:
    """Return a strict boolean flag; do not coerce strings or numbers."""
    value = row.get(key)
    return value if isinstance(value, bool) else None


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
        # DataTables-style endpoints return a page in "data" while
        # recordsTotal describes the full result set, not the current page.
        try:
            start = int(payload.get("start", 0))
            total = int(payload["recordsTotal"]) if "recordsTotal" in payload else None
            filtered = int(payload["recordsFiltered"]) if "recordsFiltered" in payload else None
        except (TypeError, ValueError):
            raise ValueError("IDX pagination metadata must contain integers") from None
        if start < 0:
            raise ValueError("IDX start offset cannot be negative")
        if total is not None and total < 0:
            raise ValueError("IDX recordsTotal cannot be negative")
        if filtered is not None and filtered < 0:
            raise ValueError("IDX recordsFiltered cannot be negative")
        if total is not None and start + len(rows) > total:
            raise ValueError(
                f"IDX page exceeds recordsTotal: start={start}, rows={len(rows)}, total={total}"
            )
        if filtered is not None:
            if filtered < len(rows):
                raise ValueError("IDX recordsFiltered is smaller than the returned page")
            if total is not None and filtered > total:
                raise ValueError("IDX recordsFiltered cannot exceed recordsTotal")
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
        security_flags = {
            label: _optional_bool(row, source_key)
            for label, source_key in _SECURITY_FLAG_KEYS.items()
        }
        normalized.append({
            "stock_code": code,
            "stock_name": str(raw_name).strip(),
            "listing_date": _first(row, _DATE_KEYS),
            "listed_shares": shares,
            "listing_board": _first(row, _BOARD_KEYS),
            "issuer_security_flags": security_flags,
            "issuer_type_label": _first(row, ("JenisEmiten", "jenisEmiten")),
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
