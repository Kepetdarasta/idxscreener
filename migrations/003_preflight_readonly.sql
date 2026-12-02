-- READ-ONLY preflight for IDX Screener V3. Run against a staging clone first.
-- No DDL or data mutation is performed by this script.

-- 1) Confirm required base objects and exact column definitions.
SELECT table_name, column_name, data_type, udt_name, is_nullable,
       column_default, numeric_precision, numeric_scale
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('daily_ohlcv', 'etl_log', 'stocks', 'screening_results',
                     'phase_history', 'swing_signals', 'swing_trades')
ORDER BY table_name, ordinal_position;

-- 2) Confirm unique/primary constraints used by ON CONFLICT.
SELECT tc.table_name, tc.constraint_name, tc.constraint_type,
       string_agg(kcu.column_name, ', ' ORDER BY kcu.ordinal_position) AS columns
FROM information_schema.table_constraints tc
LEFT JOIN information_schema.key_column_usage kcu
  ON tc.constraint_catalog = kcu.constraint_catalog
 AND tc.constraint_schema = kcu.constraint_schema
 AND tc.constraint_name = kcu.constraint_name
 AND tc.table_name = kcu.table_name
WHERE tc.table_schema = 'public'
  AND tc.table_name IN ('daily_ohlcv', 'market_index', 'stocks',
                        'swing_signals', 'swing_trades')
GROUP BY tc.table_name, tc.constraint_name, tc.constraint_type
ORDER BY tc.table_name, tc.constraint_type, tc.constraint_name;

-- 3) Inspect indexes (including unique indexes that may not be represented
-- by a named table constraint).
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
  AND tablename IN ('daily_ohlcv', 'market_index', 'stocks',
                    'swing_signals', 'swing_trades')
ORDER BY tablename, indexname;

-- 4) Check duplicate natural keys before relying on upsert.
SELECT stock_code, trade_date, COUNT(*) AS duplicate_count
FROM daily_ohlcv
GROUP BY stock_code, trade_date
HAVING COUNT(*) > 1
ORDER BY duplicate_count DESC
LIMIT 100;

-- 5) Inspect historical volume/value semantics. This does not infer units.
SELECT COUNT(*) AS rows_total,
       COUNT(*) FILTER (WHERE volume = 0) AS zero_volume_rows,
       COUNT(*) FILTER (WHERE value = 0) AS zero_value_rows,
       COUNT(*) FILTER (WHERE frequency = 0) AS zero_frequency_rows,
       MIN(trade_date) AS first_trade_date,
       MAX(trade_date) AS latest_trade_date,
       COUNT(DISTINCT stock_code) AS symbols
FROM daily_ohlcv;

-- 6) Check whether the V3 migration has already been applied.
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name = 'daily_ohlcv'
  AND column_name IN ('volume_unit', 'value_source', 'source_name', 'ingested_at')
ORDER BY column_name;

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name IN ('data_source_log', 'data_quality_log')
ORDER BY table_name;

-- 7) Verify legacy timestamps are TIMESTAMP WITHOUT TIME ZONE and inspect
-- database/session timezone. Do not reinterpret historical values blindly.
SHOW TIME ZONE;
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name = 'etl_log'
  AND column_name IN ('started_at', 'finished_at');

-- 8) ETL freshness and status.
SELECT process_name, status, COUNT(*) AS runs,
       MAX(run_date) AS latest_run_date,
       MAX(finished_at) AS latest_finished_at
FROM etl_log
GROUP BY process_name, status
ORDER BY process_name, status;
