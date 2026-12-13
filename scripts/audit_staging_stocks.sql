-- Read-only aggregate audit of the historical Excel-imported stock master.
-- The workflow enforces default_transaction_read_only=on and verifies neondb STAGING.
WITH rows AS (
    SELECT to_jsonb(s) AS j
    FROM public.stocks AS s
),
board_counts AS (
    SELECT
        COALESCE(
            NULLIF(j->>'listing_board', ''),
            NULLIF(j->>'board', ''),
            'NOT_AVAILABLE'
        ) AS board,
        COUNT(*) AS row_count
    FROM rows
    GROUP BY 1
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
