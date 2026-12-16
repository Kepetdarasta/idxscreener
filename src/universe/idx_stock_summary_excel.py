"""Offline reader for the official IDX Stock Summary Excel export.

This adapter does not classify instruments or mutate the master universe.
It reconciles the export against a frozen candidate snapshot and deliberately
never infers delisting from absence in a daily trading summary.
"""
from __future__ import annotations

import csv
import hashlib
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


EXPECTED_HEADERS = (
    "No", "Kode Saham", "Nama Perusahaan", "Remarks", "Sebelumnya",
    "Open Price", "Tanggal Perdagangan Terakhir", "First Trade",
    "Tertinggi", "Terendah", "Penutupan", "Selisih", "Volume", "Nilai",
    "Frekuensi", "Index Individual", "Offer", "Offer Volume", "Bid",
    "Bid Volume", "Listed Shares", "Tradeble Shares", "Weight For Index",
    "Foreign Sell", "Foreign Buy", "Non Regular Volume",
    "Non Regular Value", "Non Regular Frequency",
)
NUMERIC_HEADERS = set(EXPECTED_HEADERS) - {
    "Kode Saham", "Nama Perusahaan", "Remarks",
    "Tanggal Perdagangan Terakhir",
}
_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "jun": 6,
    "jul": 7, "agu": 8, "sep": 9, "okt": 10, "nov": 11, "des": 12,
}
_CODE_RE = re.compile(r"^[A-Z0-9.]+$")


def parse_indonesian_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})", text)
    if not match:
        raise ValueError(f"Unsupported IDX Excel date: {value!r}")
    day, month, year = int(match.group(1)), _MONTHS.get(match.group(2).lower()), int(match.group(3))
    if month is None:
        raise ValueError(f"Unknown Indonesian month in date: {value!r}")
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        raise ValueError(f"Invalid IDX Excel date: {value!r}") from None


def _number(value: Any, field: str) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError(f"Invalid numeric value for {field}: {value!r}")
    try:
        result = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        raise ValueError(f"Invalid numeric value for {field}: {value!r}") from None
    if result != result or result in (float("inf"), float("-inf")):
        raise ValueError(f"Non-finite numeric value for {field}: {value!r}")
    return result


def load_candidate_codes(csv_path: str | Path) -> set[str]:
    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "stock_code" not in reader.fieldnames:
            raise ValueError("Candidate CSV must contain stock_code header")
        codes: set[str] = set()
        for row in reader:
            code = str(row.get("stock_code") or "").strip().upper()
            if not code or not _CODE_RE.fullmatch(code):
                raise ValueError(f"Invalid candidate stock_code: {code!r}")
            if code in codes:
                raise ValueError(f"Duplicate candidate stock_code: {code}")
            codes.add(code)
    return codes


def read_idx_stock_summary_xlsx(
    xlsx_path: str | Path,
    *,
    candidate_csv_path: str | Path,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    """Read and reconcile a manual IDX export; no delisting inference or writes."""
    path = Path(xlsx_path)
    raw_bytes = path.read_bytes()
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        selected_sheet = sheet_name or workbook.sheetnames[0]
        if selected_sheet not in workbook.sheetnames:
            raise ValueError(f"Sheet not found: {selected_sheet}")
        sheet = workbook[selected_sheet]
        iterator = sheet.iter_rows(values_only=True)
        try:
            headers = tuple(str(value).strip() if value is not None else "" for value in next(iterator))
        except StopIteration:
            raise ValueError("IDX Excel sheet is empty") from None
        if headers != EXPECTED_HEADERS:
            missing = sorted(set(EXPECTED_HEADERS) - set(headers))
            extra = sorted(set(headers) - set(EXPECTED_HEADERS))
            raise ValueError(f"Unexpected IDX Excel headers; missing={missing}, extra={extra}")

        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        snapshot_dates: set[str] = set()
        for row_number, values in enumerate(iterator, start=2):
            if not values or all(value is None for value in values):
                continue
            if len(values) != len(headers):
                raise ValueError(f"Row {row_number} has {len(values)} cells; expected {len(headers)}")
            raw = dict(zip(headers, values))
            code = str(raw["Kode Saham"] or "").strip().upper()
            if not _CODE_RE.fullmatch(code):
                raise ValueError(f"Invalid Kode Saham at row {row_number}: {code!r}")
            if code in seen:
                raise ValueError(f"Duplicate Kode Saham in Excel: {code}")
            seen.add(code)
            market_date = parse_indonesian_date(raw["Tanggal Perdagangan Terakhir"])
            snapshot_dates.add(market_date)
            normalized: dict[str, Any] = {
                "row_number": row_number,
                "stock_code": code,
                "stock_name": str(raw["Nama Perusahaan"] or "").strip() or None,
                "remarks_raw": raw["Remarks"],
                "last_trading_date": market_date,
                "source_fields": raw,
            }
            for field in NUMERIC_HEADERS:
                normalized[field.lower().replace(" ", "_")] = _number(raw[field], field)
            rows.append(normalized)

        if not rows:
            raise ValueError("IDX Excel export contains no stock rows")
        if len(snapshot_dates) != 1:
            raise ValueError(f"Mixed or missing trading dates in workbook: {sorted(snapshot_dates)}")

        baseline = load_candidate_codes(candidate_csv_path)
        exported = set(seen)
        return {
            "source_file": path.name,
            "source_sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "sheet_name": selected_sheet,
            "snapshot_date": next(iter(snapshot_dates)),
            "row_count": len(rows),
            "unique_code_count": len(exported),
            "baseline_candidate_count": len(baseline),
            "matched_baseline_codes": sorted(exported & baseline),
            "new_codes_quarantined": sorted(exported - baseline),
            "baseline_codes_absent_from_daily_export": sorted(baseline - exported),
            "rows": rows,
            "delisting_policy": (
                "Absence from a daily Stock Summary export is NOT evidence of delisting. "
                "Baseline codes absent from this file are retained in the master candidate "
                "history and marked NOT_OBSERVED_IN_THIS_DAILY_EXPORT; no delisting status "
                "is assigned. New codes are quarantined until independently verified."
            ),
            "database_write_performed": False,
        }
    finally:
        workbook.close()
