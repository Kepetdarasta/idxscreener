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
    raise ValueError(f"Unsupported {field}: {value!r}")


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
        missing = [header for header in _REQUIRED_HEADERS if header not in row]
        if missing:
            raise ValueError(
                f"Workbook row {row_number} missing required headers: {', '.join(missing)}"
            )
        code = str(row.get("Stock Code") or "").strip().upper()
        if not _CODE_PATTERN.fullmatch(code):
            raise ValueError(f"Invalid Stock Code at row {row_number}: {row.get('Stock Code')!r}")
        if code in seen:
            raise ValueError(f"Duplicate Stock Code in Stock Summary workbook: {code}")
        seen.add(code)

        record_no = _parse_number(row.get("No"), "No")
        if not isinstance(record_no, int) or record_no <= 0:
            raise ValueError(f"No must be a positive integer at row {row_number}")
        last_trading_date = _parse_date(row.get("Last Trading Date"), "Last Trading Date")
        record: dict[str, Any] = {
            "record_no": record_no,
            "stock_code": code,
            "company_name": str(row.get("Company Name") or "").strip() or None,
            "snapshot_date": snapshot,
            "last_trading_date": last_trading_date,
            "remarks_raw": row.get("Remarks"),
            "source_filename": source_filename.strip(),
            "retrieved_at": retrieved,
            "source_fields": dict(row),
        }
        for header in _NUMERIC_HEADERS:
            target = "tradeable_shares" if header == "Tradeble Shares" else header.lower().replace(" ", "_")
            record[target] = _parse_number(row.get(header), header)
        normalized.append(record)

    if not normalized:
        raise ValueError("Stock Summary workbook contains no data rows")
    record_numbers = [row["record_no"] for row in normalized]
    if len(set(record_numbers)) != len(record_numbers):
        raise ValueError("Duplicate row number in Stock Summary workbook")
    return normalized
