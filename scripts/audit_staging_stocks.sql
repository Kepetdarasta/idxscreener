-- Read-only aggregate audit of the historical Excel-imported stock master.
-- The workflow enforces default_transaction_read_only=on and verifies neondb STAGING.
WITH rows AS (
    SELECT to_jsonb(s) AS j
    FROM public.stocks AS s
),
board_counts AS (
    SELECT
        COALESCE(NULLIF(BTRIM(j->>'board'), ''), 'NOT_AVAILABLE') AS board,
        COUNT(*) AS row_count
    FROM rows
    GROUP BY 1
),
ohlcv AS (
    SELECT
        COUNT(*) AS total_rows,
        COUNT(DISTINCT UPPER(BTRIM(stock_code))) AS distinct_stock_codes,
        MIN(trade_date) AS first_trade_date,
        MAX(trade_date) AS latest_trade_date
    FROM public.daily_ohlcv
),
coverage AS (
    SELECT
        COUNT(*) FILTER (WHERE EXISTS (
            SELECT 1 FROM public.daily_ohlcv d
            WHERE UPPER(BTRIM(d.stock_code)) = UPPER(BTRIM(r.j->>'stock_code'))
        )) AS stocks_with_ohlcv,
        COUNT(*) FILTER (WHERE NOT EXISTS (
            SELECT 1 FROM public.daily_ohlcv d
            WHERE UPPER(BTRIM(d.stock_code)) = UPPER(BTRIM(r.j->>'stock_code'))
        )) AS stocks_without_ohlcv
    FROM rows r
)
SELECT jsonb_pretty(jsonb_build_object(
    'database', current_database(),
    'generated_at', now(),
    'table', 'public.stocks',
    'total_rows', (SELECT COUNT(*) FROM rows),
    'distinct_stock_codes', (
        SELECT COUNT(DISTINCT UPPER(BTRIM(j->>'stock_code')))
        FROM rows
        WHERE NULLIF(BTRIM(j->>'stock_code'), '') IS NOT NULL
    ),
    'active_rows', (
        SELECT COUNT(*) FROM rows
        WHERE LOWER(COALESCE(j->>'is_active', '')) IN ('true', 't', '1')
    ),
    'inactive_rows', (
        SELECT COUNT(*) FROM rows
        WHERE LOWER(COALESCE(j->>'is_active', '')) IN ('false', 'f', '0')
    ),
    'unknown_active_status_rows', (
        SELECT COUNT(*) FROM rows
        WHERE LOWER(COALESCE(j->>'is_active', '')) NOT IN ('true', 't', '1', 'false', 'f', '0')
    ),
    'missing_stock_code_rows', (
        SELECT COUNT(*) FROM rows
        WHERE NULLIF(BTRIM(j->>'stock_code'), '') IS NULL
    ),
    'missing_stock_name_rows', (
        SELECT COUNT(*) FROM rows
        WHERE NULLIF(BTRIM(j->>'stock_name'), '') IS NULL
    ),
    'board_counts', COALESCE((
        SELECT jsonb_object_agg(board, row_count ORDER BY board)
        FROM board_counts
    ), '{}'::jsonb),
    'board_missing_rows', (
        SELECT COUNT(*) FROM rows
        WHERE NULLIF(BTRIM(j->>'board'), '') IS NULL
    ),
    'stocks_with_ohlcv', (SELECT stocks_with_ohlcv FROM coverage),
    'stocks_without_ohlcv', (SELECT stocks_without_ohlcv FROM coverage),
    'daily_ohlcv_total_rows', (SELECT total_rows FROM ohlcv),
    'daily_ohlcv_distinct_stock_codes', (SELECT distinct_stock_codes FROM ohlcv),
    'daily_ohlcv_first_trade_date', (SELECT first_trade_date FROM ohlcv),
    'daily_ohlcv_latest_trade_date', (SELECT latest_trade_date FROM ohlcv),
    'special_monitoring_field_present', EXISTS (
        SELECT 1 FROM rows
        WHERE j ? 'special_monitoring_status' OR j ? 'is_watchlist'
    ),
    'special_monitoring_true_rows', (
        SELECT COUNT(*) FROM rows
        WHERE LOWER(COALESCE(
            j->>'special_monitoring_status',
            j->>'is_watchlist',
            ''
        )) IN ('true', 't', '1')
    ),
    'note', 'Aggregate-only read-only audit. No stock codes or credentials are exported.'
));
