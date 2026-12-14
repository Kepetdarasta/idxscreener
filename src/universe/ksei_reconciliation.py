"""Reconcile IDX candidate issuers against a captured official KSEI Shares directory.

A KSEI Shares match confirms membership in the registered-shares directory only.
It does NOT distinguish ordinary/common from preferred shares.
No network access or database writes are performed here.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def reconcile_ksei_shares(
    candidates: list[dict[str, Any]],
    ksei_rows: list[dict[str, Any]],
    *,
    source_url: str,
    retrieved_at: datetime,
) -> dict[str, Any]:
    if retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")
    if "ksei.co.id" not in source_url.lower() or not source_url.startswith("https://"):
        raise ValueError("KSEI source must be an official HTTPS KSEI URL")
    if not candidates or not ksei_rows:
        raise ValueError("candidate and KSEI datasets must both be non-empty")

    candidate_by_code: dict[str, dict[str, Any]] = {}
    for row in candidates:
        code = str(row.get("stock_code", "")).strip().upper()
        if not code or code in candidate_by_code:
            raise ValueError(f"missing or duplicate candidate code: {code!r}")
        candidate_by_code[code] = row

    ksei_by_code: dict[str, dict[str, Any]] = {}
    for row in ksei_rows:
        raw = row.get("stock_code") or row.get("code") or row.get("Kode")
        code = str(raw or "").strip().upper()
        if not code or code in ksei_by_code:
            raise ValueError(f"missing or duplicate KSEI code: {code!r}")
        ksei_by_code[code] = row

    stamp = retrieved_at.astimezone(timezone.utc).isoformat()
    results = []
    for code, candidate in sorted(candidate_by_code.items()):
        match = ksei_by_code.get(code)
        results.append({
            **candidate,
            "ksei_share_directory_match": match is not None,
            "instrument_type_status": (
                "SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN"
                if match is not None else "REVIEW_REQUIRED"
            ),
            "ordinary_share_verified": False,
            "evidence": ({
                "publisher": "Kustodian Sentral Efek Indonesia",
                "source_url": source_url,
                "source_category": "Registered Securities - Shares",
                "retrieved_at": stamp,
                "matched_code": code,
                "description": match.get("description") or match.get("Deskripsi"),
            } if match is not None else None),
        })

    matched = sum(1 for row in results if row["ksei_share_directory_match"])
    return {
        "schema_version": 1,
        "source_url": source_url,
        "retrieved_at": stamp,
        "candidate_count": len(candidate_by_code),
        "ksei_directory_count": len(ksei_by_code),
        "matched_share_security_count": matched,
        "not_found_in_ksei_shares_count": len(results) - matched,
        "ordinary_share_verified_count": 0,
        "records": results,
        "classification_note": (
            "KSEI Shares membership confirms registered-share directory presence only; "
            "it does not distinguish ordinary/common from preferred shares. "
            "No candidate is classified as an ordinary share by this reconciliation."
        ),
    }
