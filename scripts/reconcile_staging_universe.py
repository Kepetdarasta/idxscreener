#!/usr/bin/env python3
"""Read-only reconciliation of the dated IDX workbook code list against Neon STAGING."""
import csv
import json
import os
import subprocess
from pathlib import Path

source = Path("data/universe/idx_universe_codes_20261219.csv")
with source.open(newline="", encoding="utf-8-sig") as handle:
    rows = list(csv.DictReader(handle))
codes = [row.get("stock_code", "").strip().upper() for row in rows]
if not codes or any(not code for code in codes):
    raise SystemExit("Source CSV is empty or contains blank stock_code values.")
if len(codes) != len(set(codes)):
    raise SystemExit("Source CSV contains duplicate stock codes.")
if len(codes) != 945:
    raise SystemExit(f"Expected 945 source codes; found {len(codes)}.")

values = ",\n".join("(" + "'" + code.replace("'", "''") + "'" + ")" for code in codes)
query = f"""
WITH source_codes(stock_code) AS (VALUES
{values}
),
master AS (
  SELECT UPPER(BTRIM(stock_code)) AS stock_code, COUNT(*) AS rows_per_code
  FROM public.stocks
  WHERE NULLIF(BTRIM(stock_code), '') IS NOT NULL
  GROUP BY 1
),
ohlcv AS (
  SELECT UPPER(BTRIM(stock_code)) AS stock_code, COUNT(*) AS candle_rows,
         MIN(trade_date) AS first_trade_date, MAX(trade_date) AS latest_trade_date
  FROM public.daily_ohlcv
  WHERE NULLIF(BTRIM(stock_code), '') IS NOT NULL
  GROUP BY 1
)
SELECT jsonb_pretty(jsonb_build_object(
  'database', current_database(),
  'generated_at', now(),
  'source_file', 'idx_universe_codes_20261219.csv',
  'source_rows', (SELECT COUNT(*) FROM source_codes),
  'source_distinct_codes', (SELECT COUNT(DISTINCT stock_code) FROM source_codes),
  'master_rows', (SELECT COUNT(*) FROM public.stocks),
  'master_distinct_codes', (SELECT COUNT(*) FROM master),
  'source_codes_in_master', (SELECT COUNT(*) FROM source_codes s JOIN master m USING (stock_code)),
  'source_codes_missing_from_master', (SELECT COUNT(*) FROM source_codes s LEFT JOIN master m USING (stock_code) WHERE m.stock_code IS NULL),
  'master_codes_not_in_source', (SELECT COUNT(*) FROM master m LEFT JOIN source_codes s USING (stock_code) WHERE s.stock_code IS NULL),
  'source_codes_with_ohlcv', (SELECT COUNT(*) FROM source_codes s JOIN ohlcv o USING (stock_code)),
  'source_codes_without_ohlcv', (SELECT COUNT(*) FROM source_codes s LEFT JOIN ohlcv o USING (stock_code) WHERE o.stock_code IS NULL),
  'ohlcv_codes_not_in_source', (SELECT COUNT(*) FROM ohlcv o LEFT JOIN source_codes s USING (stock_code) WHERE s.stock_code IS NULL),
  'source_codes_with_duplicate_master_rows', (SELECT COUNT(*) FROM master m JOIN source_codes s USING (stock_code) WHERE m.rows_per_code > 1),
  'master_rows_missing_board', (SELECT COUNT(*) FROM public.stocks WHERE NULLIF(BTRIM(board), '') IS NULL),
  'ohlcv_total_rows', (SELECT COUNT(*) FROM public.daily_ohlcv),
  'ohlcv_first_trade_date', (SELECT MIN(trade_date) FROM public.daily_ohlcv),
  'ohlcv_latest_trade_date', (SELECT MAX(trade_date) FROM public.daily_ohlcv),
  'note', 'Aggregate-only comparison. No stock-code lists or credentials are exported.'
));
"""
env = os.environ.copy()
if env.get("PGDATABASE") != "neondb":
    raise SystemExit("Refusing to run: PGDATABASE is not neondb.")
check = subprocess.run(
    ["psql", "-X", "-v", "ON_ERROR_STOP=1", "-Atc",
     "SELECT current_database() || '|' || current_user || '|' || current_setting('transaction_read_only')"],
    check=True, capture_output=True, text=True, env=env
).stdout.strip()
if check != "neondb|hybrid_preview_ro|on":
    raise SystemExit("Refusing to run: expected read-only neondb connection.")
result = subprocess.run(
    ["psql", "-X", "-v", "ON_ERROR_STOP=1", "-Atc", query],
    check=True, capture_output=True, text=True, env=env
)
report = json.loads(result.stdout)
if report.get("database") != "neondb" or report.get("source_rows") != 945:
    raise SystemExit("Reconciliation report failed validation.")
Path("idxscreener_staging_universe_reconciliation.json").write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
for key, value in report.items():
    if key != "generated_at":
        print(f"{key}: {value}")
