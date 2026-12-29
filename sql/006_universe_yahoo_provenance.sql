-- 006: Add auditable universe and Yahoo OHLCV provenance fields.
-- Additive only. Existing OHLCV rows are intentionally left with NULL provenance.
BEGIN;

ALTER TABLE public.stocks
    ADD COLUMN IF NOT EXISTS instrument_type varchar(30),
    ADD COLUMN IF NOT EXISTS instrument_type_verified boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS listing_status varchar(30) NOT NULL DEFAULT 'UNKNOWN',
    ADD COLUMN IF NOT EXISTS listing_source_url text,
    ADD COLUMN IF NOT EXISTS listing_snapshot_date date,
    ADD COLUMN IF NOT EXISTS trading_status varchar(20) NOT NULL DEFAULT 'UNKNOWN',
    ADD COLUMN IF NOT EXISTS special_monitoring_status boolean NOT NULL DEFAULT false;

ALTER TABLE public.daily_ohlcv
    ADD COLUMN IF NOT EXISTS source varchar(40),
    ADD COLUMN IF NOT EXISTS source_version varchar(80),
    ADD COLUMN IF NOT EXISTS price_adjustment varchar(20),
    ADD COLUMN IF NOT EXISTS volume_unit varchar(20),
    ADD COLUMN IF NOT EXISTS volume_unit_evidence text,
    ADD COLUMN IF NOT EXISTS value_source varchar(60),
    ADD COLUMN IF NOT EXISTS frequency_source varchar(60),
    ADD COLUMN IF NOT EXISTS ingested_at timestamptz;

COMMENT ON COLUMN public.daily_ohlcv.volume IS
    'Traded volume in shares (not lots). Yahoo Finance .JK daily volume matched public IDX Stock Summary for AADI, AALI and ACES on 2026-11-20; IDX round lot is 100 shares.';

COMMENT ON COLUMN public.daily_ohlcv.price_adjustment IS
    'Source price adjustment semantics. Yahoo auto_adjust=False is recorded as unknown until corporate-action normalization is reconciled.';

COMMENT ON COLUMN public.daily_ohlcv.value IS
    'Transaction value in IDR when supplied by a verified source; Yahoo-only rows use 0 with value_source=not_available_from_yahoo.';

COMMENT ON COLUMN public.daily_ohlcv.frequency IS
    'Transaction frequency when supplied by a verified source; Yahoo-only rows use 0 with frequency_source=not_available_from_yahoo.';

COMMIT;
