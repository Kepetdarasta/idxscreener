"""Load the human review register into canonical evidence records.

This is a local, read-only adapter. It performs no network or database access.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from src.universe.import_plan import build_stocks_import_plan


_EVIDENCE_FIELDS = (
    ("publisher", "publisher"),
    ("security_identifier", "security_identifier"),
    ("source_url", "source_url"),
    ("document_title", "document_title"),
    ("retrieved_on", "retrieved_on"),
    ("effective_date", "effective_date"),
    ("reference", "reference"),
    ("reviewer", "reviewer"),
)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any, field: str) -> bool:
    normalized = _text(value).lower()
    if normalized not in {"true", "false"}:
        raise ValueError(f"{field} must be exactly true or false")
    return normalized == "true"


def _evidence(row: dict[str, str], prefix: str) -> dict[str, str] | None:
    keys = [f"{prefix}_{column}" for column, _ in _EVIDENCE_FIELDS]
    values = [_text(row.get(key)) for key in keys]
    if not any(values):
        return None
    return {
        target: _text(row.get(f"{prefix}_{source}"))
        for source, target in _EVIDENCE_FIELDS
    }


def load_review_register(
    register_path: str | Path,
    metadata_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Map the flat review CSV to evidence.py's nested canonical schema."""
    with Path(register_path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "stock_code" not in reader.fieldnames:
            raise ValueError("review register must contain stock_code")
        rows = list(reader)

    metadata: dict[str, dict[str, str]] = {}
    if metadata_path:
        with Path(metadata_path).open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            required = {"stock_code", "stock_name"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValueError("metadata CSV must contain stock_code and stock_name")
            for item in reader:
                code = _text(item.get("stock_code")).upper()
                if not code or code in metadata:
                    raise ValueError(f"metadata contains blank or duplicate stock_code: {code}")
                metadata[code] = item

    output: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        code = _text(row.get("stock_code")).upper()
        if not code or code in seen:
            raise ValueError(f"review register contains blank or duplicate stock_code: {code}")
        seen.add(code)
        extra = metadata.get(code, {})
        instrument_class = _text(row.get("instrument_type")).upper() or "UNKNOWN"
        listing_status = _text(row.get("listing_status")).upper() or "UNKNOWN"
        trading_status = _text(row.get("trading_status")).upper() or "UNKNOWN"
        record = {
            "stock_code": code,
            "stock_name": _text(extra.get("stock_name") or row.get("stock_name")),
            "listing_board": _text(extra.get("listing_board") or row.get("listing_board")) or None,
            "instrument_class": instrument_class,
            "class_evidence": _evidence(row, "class_evidence"),
            "listing_status": listing_status,
            "listing_evidence": _evidence(row, "listing_evidence"),
            "trading_status": trading_status,
            "trading_evidence": None,
        }
        # The review register currently stores only partial trading provenance.
        # Never fabricate missing fields or promote trading status from it.
        if trading_status != "UNKNOWN":
            trading_evidence = {
                "publisher": _text(row.get("trading_evidence_publisher")),
                "source_url": _text(row.get("trading_evidence_source_url")),
                "document_title": _text(row.get("trading_evidence_document_title")),
                "retrieved_on": _text(row.get("trading_evidence_retrieved_on")),
                "effective_date": _text(row.get("trading_evidence_effective_date")),
                "reference": _text(row.get("trading_evidence_reference")),
                "reviewer": _text(row.get("trading_evidence_reviewer")),
            }
            record["trading_evidence"] = trading_evidence

        # Validate the register's boolean columns instead of trusting or ignoring them.
        if "ordinary_share_verified" in row and _text(row.get("ordinary_share_verified")):
            _bool(row["ordinary_share_verified"], "ordinary_share_verified")
        if "listing_status_verified" in row and _text(row.get("listing_status_verified")):
            _bool(row["listing_status_verified"], "listing_status_verified")
        output.append(record)
    return output


def build_review_register_dry_run(
    register_path: str | Path,
    metadata_path: str | Path | None = None,
) -> dict[str, Any]:
    records = load_review_register(register_path, metadata_path)
    plan = build_stocks_import_plan(records)
    metadata_stats = None
    if metadata_path:
        metadata_stats = {
            "matched_candidate_count": sum(bool(row.get("stock_name")) for row in records),
            "missing_stock_name_count": sum(not bool(row.get("stock_name")) for row in records),
            "missing_listing_board_count": sum(not bool(row.get("listing_board")) for row in records),
        }
    return {
        "source": str(register_path),
        "candidate_count": len(records),
        "metadata_source": str(metadata_path) if metadata_path else None,
        "metadata": metadata_stats,
        "database_write_performed": False,
        "plan": plan,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a read-only IDX universe import plan.")
    parser.add_argument("--register", required=True, help="Path to review-register CSV")
    parser.add_argument("--metadata", help="Optional CSV with stock_code,stock_name[,listing_board]")
    parser.add_argument("--output", help="Optional JSON output path; defaults to stdout")
    args = parser.parse_args()
    report = build_review_register_dry_run(args.register, args.metadata)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
