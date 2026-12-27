"""Pure, fail-closed parser for IDX Stock Summary response pages.

No HTTP transport, persistence, or instrument/listing classification belongs here.
The accepted keys are based on a candidate response contract and must be checked
against an official sample before any live integration is enabled.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timezone
from typing import Any


_REQUIRED_ROW_KEYS = ("StockCode", "Date")
_NUMERIC_FIELDS = (
    "Previous", "OpenPrice", "FirstTrade", "High", "Low", "Close",
    "Change", "Volume", "Value", "Frequency", "ListedShares",
    "TradebleShares", "Bid", "Offer", "BidVolume", "OfferVolume",
    "ForeignBuy", "ForeignSell", "NonRegularVolume", "NonRegularValue",
    "NonRegularFrequency", "WeightForIndex",
)
_CODE_PATTERN = re.compile(r"^[A-Z0-9.]+$")


def _as_nonnegative_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an integer") from None
    if str(value).strip() not in {str(parsed), f"{parsed}.0"} or parsed < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return parsed


def _parse_market_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Unsupported Stock Summary date: {value!r}")


def extract_stock_summary_page(payload: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Validate one DataTables-style page; return raw rows and pagination metadata."""
    if not isinstance(payload, dict):
        raise ValueError("Stock Summary payload must be an object")
    rows = payload.get("data")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Stock Summary data must be a non-empty list")
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError("Every Stock Summary row must be an object")

    meta = {
        "start": _as_nonnegative_int(payload.get("start"), "start"),
        "length": _as_nonnegative_int(payload.get("length"), "length"),
        "recordsTotal": _as_nonnegative_int(payload.get("recordsTotal"), "recordsTotal"),
        "recordsFiltered": _as_nonnegative_int(payload.get("recordsFiltered"), "recordsFiltered"),
    }
    if meta["length"] == 0:
        raise ValueError("length must be greater than zero")
    if meta["recordsFiltered"] > meta["recordsTotal"]:
        raise ValueError("recordsFiltered cannot exceed recordsTotal")
    if meta["recordsFiltered"] < len(rows):
        raise ValueError("recordsFiltered is smaller than returned page")
    if len(rows) > meta["length"]:
        raise ValueError("returned page exceeds requested length")
    if meta["start"] + len(rows) > meta["recordsFiltered"]:
        raise ValueError("page exceeds recordsFiltered")

    for index, row in enumerate(rows):
        for key in _REQUIRED_ROW_KEYS:
            if row.get(key) is None or not str(row[key]).strip():
                raise ValueError(f"Stock Summary row {index} missing {key}")
        _parse_market_date(row["Date"])
    return rows, meta


def _snake_case(value: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", value).lower()


def normalize_stock_summary_row(row: dict[str, Any], *, retrieved_at: datetime) -> dict[str, Any]:
    """Normalize observations while preserving original source fields."""
    if not isinstance(row, dict):
        raise ValueError("Stock Summary row must be an object")
    if retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")
    code = str(row.get("StockCode") or "").strip().upper()
    if not _CODE_PATTERN.fullmatch(code):
        raise ValueError(f"Invalid StockCode: {row.get('StockCode')!r}")
    market_date = _parse_market_date(row.get("Date"))
    result: dict[str, Any] = {
        "stock_code": code,
        "stock_name": str(row.get("StockName") or "").strip() or None,
        "market_date": market_date,
        "last_trading_date": (
            _parse_market_date(row["LastTradingDate"])
            if row.get("LastTradingDate") else None
        ),
        "remarks_raw": row.get("Remarks"),
        "delisting_date": (
            _parse_market_date(row["DelistingDate"])
            if row.get("DelistingDate") else None
        ),
        "source_fields": dict(row),
        "retrieved_at": retrieved_at.astimezone(timezone.utc).isoformat(),
    }
    for source_key in _NUMERIC_FIELDS:
        value = row.get(source_key)
        result_key = {
            "TradebleShares": "tradeable_shares",
            "ListedShares": "listed_shares",
        }.get(source_key, _snake_case(source_key))
        if value is None or (isinstance(value, str) and not value.strip()):
            result[result_key] = None
        else:
            try:
                parsed = float(str(value).replace(",", ""))
            except (TypeError, ValueError):
                raise ValueError(f"Invalid numeric field {source_key}: {value!r}") from None
            if not math.isfinite(parsed):
                raise ValueError(f"Non-finite numeric field {source_key}: {value!r}")
            result[result_key] = parsed
    # Preserve source spelling TradebleShares in source_fields; canonical output
    # uses tradeable_shares. Missing values remain null, never coerced to zero.
    return result


def assemble_stock_summary_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Require contiguous pages, stable totals/date, and unique tickers."""
    if not pages:
        raise ValueError("At least one Stock Summary page is required")
    assembled: list[dict[str, Any]] = []
    expected_start = 0
    expected_totals: tuple[int, int] | None = None
    expected_market_date: str | None = None
    seen: set[str] = set()
    for payload in pages:
        rows, meta = extract_stock_summary_page(payload)
        if meta["start"] != expected_start:
            raise ValueError("Stock Summary pages are not contiguous")
        totals = (meta["recordsTotal"], meta["recordsFiltered"])
        if expected_totals is None:
            expected_totals = totals
        elif totals != expected_totals:
            raise ValueError("Stock Summary totals changed between pages")
        for row in rows:
            market_date = _parse_market_date(row["Date"])
            if expected_market_date is None:
                expected_market_date = market_date
            elif market_date != expected_market_date:
                raise ValueError("Stock Summary market date changed within snapshot")
            code = str(row["StockCode"]).strip().upper()
            if not _CODE_PATTERN.fullmatch(code):
                raise ValueError(f"Invalid Stock Summary ticker: {code!r}")
            if code in seen:
                raise ValueError(f"Duplicate Stock Summary ticker: {code}")
            seen.add(code)
        assembled.extend(rows)
        expected_start += len(rows)
    assert expected_totals is not None
    if expected_start != expected_totals[1]:
        raise ValueError(
            f"Incomplete Stock Summary pages: received {expected_start}, "
            f"expected {expected_totals[1]}"
        )
    return assembled
