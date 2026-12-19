-- Add market activity diagnostics to screening results and latest-screening view.
-- Additive only: historical rows remain NULL (unknown; not backfilled).
-- Apply to STAGING only after reviewing the schema preflight. Do not run on production.

BEGIN;

ALTER TABLE public.screening_results
    ADD COLUMN IF NOT EXISTS market_activity_status VARCHAR(32);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'screening_results_market_activity_status_check'
          AND conrelid = 'public.screening_results'::regclass
    ) THEN
        ALTER TABLE public.screening_results
            ADD CONSTRAINT screening_results_market_activity_status_check
            CHECK (
                market_activity_status IS NULL
                OR market_activity_status IN (
                    'NORMAL',
                    'ZERO_VOLUME',
                    'POSSIBLE_SUSPENSION',
                    'NO_OBSERVATIONS',
                    'INVALID_OBSERVATION'
                )
            );
    END IF;
END $$;

COMMENT ON COLUMN public.screening_results.market_activity_status IS
    'OHLCV activity diagnostic. NULL means historical status not evaluated; this is not an official exchange suspension status.';

CREATE OR REPLACE VIEW public.v_screening_latest AS
SELECT
    sr.screen_date,
    sr.stock_code,
    s.stock_name,
    s.sector,
    sr.close_price,
    sr.volume_ratio,
    sr.signal_type,
    sr.signal_score,
    sr.phase,
    sr.range_high,
    sr.range_low,
    sr.entry_price,
    sr.stop_loss,
    sr.target_price,
    sr.risk_reward_ratio,
    sr.ma_cross_signal,
    sr.ma_cross_note,
    sr.macd_cross_signal,
    sr.macd_cross_note,
    sr.market_activity_status
FROM public.screening_results sr
JOIN public.stocks s
    ON s.stock_code::text = sr.stock_code::text
WHERE sr.screen_date = (
    SELECT MAX(screening_results.screen_date)
    FROM public.screening_results
)
ORDER BY sr.signal_score DESC;

COMMIT;
