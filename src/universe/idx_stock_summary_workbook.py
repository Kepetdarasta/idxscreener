"""Pure parser for an owner-supplied IDX Stock Summary Excel export.

The workbook is a dated snapshot, not a proven OHLCV candle feed. In particular,
"Last Trading Date" is kept separate from the workbook snapshot date. This
module does not fetch network data, persist rows, or classify instrument types.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping


_REQUIRED_HEADERS = (
    "No",
    "Stock Code",
    "Company Name",
    "Last Trading Date",
    "Previous",
    "Open Price",
    "First Trade",
    "High",
    "Low",
    "Close",
    "Change",
    "Volume",
    "Value",
    "Frequency",
    "Listed Shares",
    "Tradeble Shares",
)

_HEADER_ALIASES = {
    "Stock Code": ("Kode Saham",),
    "Company Name": ("Nama Perusahaan",),
    "Last Trading Date": ("Tanggal Perdagangan Terakhir",),
    "Previous": ("Sebelumnya",),
    "High": ("Tertinggi",),
    "Low": ("Terendah",),
    "Close": ("Penutupan",),
    "Change": ("Selisih",),
    "Value": ("Nilai",),
    "Frequency": ("Frekuensi",),
}
_INDONESIAN_MONTHS = {
    "jan": 1, "januari": 1,
    "feb": 2, "februari": 2,
    "mar": 3, "maret": 3,
    "apr": 4, "april": 4,
    "mei": 5,
    "jun": 6, "juni": 6,
    "jul": 7, "juli": 7,
    "agu": 8, "agustus": 8,
    "sep": 9, "september": 9,
    "okt": 10, "oktober": 10,
    "nov": 11, "november": 11,
    "des": 12, "desember": 12,
}

_NUMERIC_HEADERS = (
    "Previous",
    "Open Price",
    "First Trade",
    "High",
    "Low",
    "Close",
    "Change",
    "Volume",
    "Value",
    "Frequency",
    "Index Individual",
    "Offer",
    "Offer Volume",
    "Bid",
    "Bid Volume",
    "Listed Shares",
    "Tradeble Shares",
    "Weight For Index",
    "Foreign Sell",
    "Foreign Buy",
    "Non Regular Volume",
    "Non Regular Value",
    "Non Regular Frequency",
)
_CODE_PATTERN = re.compile(r"^[A-Z0-9.]+$")


def _parse_date(value: Any, field: str) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raw = str(value or "").strip()
    for fmt in ("%d %b %Y", "%Y-%m-%d", "%d %B %Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    # IDX workbook exports may use Indonesian month names, for example
    # "16 Des 2026". Normalize this lexical form without changing its meaning.
    match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})", raw)
    if match:
        day, month_name, year = match.groups()
        month = _INDONESIAN_MONTHS.get(month_name.lower())
        if month:
            try:
                return date(int(year), month, int(day)).isoformat()
            except ValueError:
                pass
    raise ValueError(f"Unsupported {field}: {value!r}")


def _normalize_headers(row: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize known Indonesian workbook labels to the English export schema."""
    normalized = dict(row)
    for canonical, aliases in _HEADER_ALIASES.items():
        for alias in aliases:
            if alias not in row:
                continue
            alias_value = row[alias]
            canonical_value = normalized.get(canonical)
            alias_present = alias_value is not None and str(alias_value).strip() != ""
            canonical_present = canonical_value is not None and str(canonical_value).strip() != ""
            if alias_present and canonical_present and alias_value != canonical_value:
                raise ValueError(
                    f"Conflicting workbook headers for {canonical}: "
                    f"{canonical_value!r} vs {alias_value!r}"
                )
            if alias_present and not canonical_present:
                normalized[canonical] = alias_value
    return normalized


def _parse_number(value: Any, field: str) -> int | float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} must be numeric, not boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{field} must be finite")
        return value
    raw = str(value).strip().replace(",", "")
    try:
        parsed = Decimal(raw)
    except InvalidOperation:
        raise ValueError(f"Invalid numeric field {field}: {value!r}") from None
    if not parsed.is_finite():
        raise ValueError(f"Non-finite numeric field {field}: {value!r}")
    return int(parsed) if parsed == parsed.to_integral_value() else float(parsed)


def parse_stock_summary_workbook(
    rows: Iterable[Mapping[str, Any]],
    *,
    snapshot_date: date | str,
    source_filename: str,
    retrieved_at: datetime,
) -> list[dict[str, Any]]:
    """Normalize workbook rows while retaining provenance and raw observations.

    snapshot_date is the date encoded by the supplied export's filename. It is
    deliberately not inferred from "Last Trading Date", which may be stale for
    a particular security and is not necessarily the observation date.
    """
    if not isinstance(source_filename, str) or not source_filename.strip():
        raise ValueError("source_filename is required")
    if not isinstance(retrieved_at, datetime) or retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")
    snapshot = _parse_date(snapshot_date, "snapshot_date")
    retrieved = retrieved_at.astimezone(timezone.utc).isoformat()

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row_number, row in enumerate(rows, start=2):
        if not isinstance(row, Mapping):
            raise ValueError(f"Workbook row {row_number} must be a mapping")
        normalized_row = _normalize_headers(row)
        missing = [header for header in _REQUIRED_HEADERS if header not in normalized_row]
        if missing:
            raise ValueError(
                f"Workbook row {row_number} missing required headers: {', '.join(missing)}"
            )
        code = str(normalized_row.get("Stock Code") or "").strip().upper()
        if not _CODE_PATTERN.fullmatch(code):
            raise ValueError(f"Invalid Stock Code at row {row_number}: {row.get('Stock Code')!r}")
        if code in seen:
            raise ValueError(f"Duplicate Stock Code in Stock Summary workbook: {code}")
        seen.add(code)

        record_no = _parse_number(normalized_row.get("No"), "No")
        if not isinstance(record_no, int) or record_no <= 0:
            raise ValueError(f"No must be a positive integer at row {row_number}")
        last_trading_date = _parse_date(normalized_row.get("Last Trading Date"), "Last Trading Date")
        record: dict[str, Any] = {
            "record_no": record_no,
            "stock_code": code,
            "company_name": str(normalized_row.get("Company Name") or "").strip() or None,
            "snapshot_date": snapshot,
            "last_trading_date": last_trading_date,
            "remarks_raw": normalized_row.get("Remarks"),
            "source_filename": source_filename.strip(),
            "retrieved_at": retrieved,
            "source_fields": dict(row),
        }
        for header in _NUMERIC_HEADERS:
            target = "tradeable_shares" if header == "Tradeble Shares" else header.lower().replace(" ", "_")
            record[target] = _parse_number(normalized_row.get(header), header)
        normalized.append(record)

    if not normalized:
        raise ValueError("Stock Summary workbook contains no data rows")
    record_numbers = [row["record_no"] for row in normalized]
    if len(set(record_numbers)) != len(record_numbers):
        raise ValueError("Duplicate row number in Stock Summary workbook")
    return normalized
