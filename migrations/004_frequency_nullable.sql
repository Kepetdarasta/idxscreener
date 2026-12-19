-- IDX Screener: stop fabricating trade frequency for Yahoo Finance OHLCV.
-- Based on the 2026-12-02 staging preflight:
--   daily_ohlcv.frequency INTEGER NOT NULL DEFAULT 0
--   4,050 / 4,050 existing rows have frequency = 0
-- Yahoo Finance does not provide transaction frequency. NULL means unavailable;
-- zero must mean a measured zero, not a missing provider field.
--
-- This migration changes column metadata only. It does NOT rewrite historical
-- frequency values. Existing zeros remain legacy/unverified until separately
-- reviewed and explicitly approved for data correction.
--
-- Apply to staging only after backup and a fresh preflight. Do not run on
-- production without separate explicit approval.

BEGIN;

ALTER TABLE public.daily_ohlcv
    ALTER COLUMN frequency DROP NOT NULL,
    ALTER COLUMN frequency DROP DEFAULT;

COMMENT ON COLUMN public.daily_ohlcv.frequency IS
    'Number of transactions during the trading day. NULL means unavailable from the source; never substitute zero for missing frequency. Legacy zero values are unverified and must not be assumed to be measured transaction counts.';

COMMIT;
