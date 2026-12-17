"""Capture KSEI's public registered-shares table and reconcile IDX candidates.

Network access is limited to the official KSEI shares page. No database access.
The report confirms registered-shares directory membership only, not ordinary
versus preferred share class.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.universe.ksei_reconciliation import reconcile_ksei_shares

SOURCE_URL = "https://web.ksei.co.id/services/registered-securities/shares?setLocale=en-US"
CANDIDATES = Path("data/universe/idx_universe_codes_20261213.csv")
OUTPUT_JSON = Path("ksei_idx_candidate_reconciliation.json")
OUTPUT_CSV = Path("ksei_idx_candidate_reconciliation.csv")


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.in_table = False
        self.in_row = False
        self.in_cell = False
        self.cell = ""
        self.row = []
        self.table = []

    def handle_starttag(self, tag, attrs):
        if tag == "table" and not self.in_table:
            self.in_table = True
            self.table = []
        elif self.in_table and tag == "tr":
            self.in_row = True
            self.row = []
        elif self.in_row and tag in ("td", "th"):
            self.in_cell = True
            self.cell = ""

    def handle_data(self, data):
        if self.in_cell:
            self.cell += data

    def handle_endtag(self, tag):
        if self.in_cell and tag in ("td", "th"):
            self.row.append(" ".join(self.cell.split()))
            self.in_cell = False
        elif self.in_row and tag == "tr":
            if self.row:
                self.table.append(self.row)
            self.in_row = False
        elif tag == "table" and self.in_table:
            self.tables.append(self.table)
            self.in_table = False


def parse_ksei_table(html: str) -> list[dict[str, str]]:
    parser = TableParser()
    parser.feed(html)
    for table in parser.tables:
        if not table:
            continue
        header = [x.casefold() for x in table[0]]
        aliases = {
            "code": ("kode", "code"),
            "description": ("deskripsi", "description"),
            "registrar": ("biro administrasi efek", "registrars"),
            "nominal": ("nominal",),
        }
        indexes = {}
        for field, names in aliases.items():
            found = next((header.index(name) for name in names if name in header), None)
            if found is not None:
                indexes[field] = found
        if not {"code", "description"}.issubset(indexes):
            continue
        records = []
        for row in table[1:]:
            if len(row) <= max(indexes.values()):
                continue
            code = row[indexes["code"]].strip().upper()
            if not code or code in ("KODE", "CODE"):
                continue
            records.append({
                "stock_code": code,
                "description": row[indexes["description"]],
                "registrar": row[indexes["registrar"]] if "registrar" in indexes else "",
                "nominal": row[indexes["nominal"]] if "nominal" in indexes else "",
            })
        if records:
            codes = [r["stock_code"] for r in records]
            if len(codes) != len(set(codes)):
                raise ValueError("KSEI table contains duplicate codes")
            return records
    raise ValueError("Could not find a recognizable KSEI shares table in HTML")


def main() -> int:
    request = Request(SOURCE_URL, headers={"User-Agent": "IdxScreener-universe-audit/1.0"})
    last_error = None
    for attempt in range(1, 5):
        try:
            with urlopen(request, timeout=45) as response:
                if response.status != 200:
                    raise RuntimeError(f"KSEI returned HTTP {response.status}")
                content_type = response.headers.get("Content-Type", "")
                if "html" not in content_type.lower():
                    raise RuntimeError(f"Unexpected KSEI content type: {content_type}")
                html = response.read().decode("utf-8", errors="strict")
            break
        except HTTPError as exc:
            last_error = exc
            if exc.code not in (500, 502, 503, 504) or attempt == 4:
                raise
            print(f"KSEI temporarily returned HTTP {exc.code}; retry {attempt}/3")
        except (URLError, TimeoutError) as exc:
            last_error = exc
            if attempt == 4:
                raise
            print(f"KSEI connection error; retry {attempt}/3: {exc}")
        time.sleep(2 ** attempt)
    else:
        raise RuntimeError(f"KSEI request failed after retries: {last_error}")

    ksei_rows = parse_ksei_table(html)
    if len(ksei_rows) < 500:
        raise RuntimeError(f"Suspiciously incomplete KSEI table: {len(ksei_rows)} rows")

    with CANDIDATES.open(newline="", encoding="utf-8-sig") as handle:
        candidates = [{"stock_code": row["stock_code"].strip().upper()}
                      for row in csv.DictReader(handle)]
    if len(candidates) != 944 or len({r["stock_code"] for r in candidates}) != 944:
        raise RuntimeError("IDX candidate CSV must contain exactly 944 unique codes")

    report = reconcile_ksei_shares(
        candidates,
        ksei_rows,
        source_url=SOURCE_URL,
        retrieved_at=datetime.now(timezone.utc),
    )
    report["ksei_capture_row_count"] = len(ksei_rows)
    report["source_content_type"] = content_type
    OUTPUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as handle:
        fields = ["stock_code", "ksei_share_directory_match",
                  "instrument_type_status", "ordinary_share_verified",
                  "evidence"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in report["records"]:
            writer.writerow({key: json.dumps(row[key], ensure_ascii=False)
                             if key == "evidence" else row[key] for key in fields})
    print(json.dumps({k: report[k] for k in (
        "candidate_count", "ksei_directory_count", "matched_share_security_count",
        "not_found_in_ksei_shares_count", "ordinary_share_verified_count"
    )}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
