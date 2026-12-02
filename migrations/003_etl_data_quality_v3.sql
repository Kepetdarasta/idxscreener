-- IDX Screener: additive ETL/data-quality migration V3.
-- Run only after a verified backup and inspection of production constraints.
-- This migration does not rewrite historical OHLCV values or infer legacy units.

BEGIN;

ALTER TABLE daily_ohlcv
    ADD COLUMN IF NOT EXISTS volume_unit VARCHAR(16),
    ADD COLUMN IF NOT EXISTS value_source VARCHAR(32),
    ADD COLUMN IF NOT EXISTS source_name VARCHAR(64),
    ADD COLUMN IF NOT EXISTS ingested_at TIMESTAMPTZ;

COMMENT ON COLUMN daily_ohlcv.volume_unit IS
    'Unit for volume on this row; new Yahoo Finance ETL rows use shares. Legacy rows remain NULL until verified.';
COMMENT ON COLUMN daily_ohlcv.value_source IS
    'Provenance for value: yfinance_close_x_volume_estimate, idx_official, or another documented source.';
COMMENT ON COLUMN daily_ohlcv.source_name IS
    'Origin of this observation, e.g. yahoo_finance.';
COMMENT ON COLUMN daily_ohlcv.ingested_at IS
    'UTC timestamp when this row was ingested.';

CREATE INDEX IF NOT EXISTS idx_daily_ohlcv_ingested_at
    ON daily_ohlcv (ingested_at DESC);

CREATE TABLE IF NOT EXISTS data_source_log (
    id BIGSERIAL PRIMARY KEY,
    process_name VARCHAR(100) NOT NULL,
    source_name VARCHAR(100) NOT NULL,
    requested_for DATE,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status VARCHAR(20) NOT NULL CHECK (status IN ('success', 'partial', 'failed', 'skipped')),
    records_received INTEGER NOT NULL DEFAULT 0 CHECK (records_received >= 0),
    records_saved INTEGER NOT NULL DEFAULT 0 CHECK (records_saved >= 0),
    records_rejected INTEGER NOT NULL DEFAULT 0 CHECK (records_rejected >= 0),
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_data_source_log_fetched
    ON data_source_log (fetched_at DESC);
CREATE INDEX IF NOT EXISTS idx_data_source_log_source_date
    ON data_source_log (source_name, requested_for DESC);

CREATE TABLE IF NOT EXISTS data_quality_log (
    id BIGSERIAL PRIMARY KEY,
    table_name VARCHAR(100) NOT NULL,
    stock_code VARCHAR(10),
    observation_date DATE,
    source_name VARCHAR(100),
    severity VARCHAR(16) NOT NULL CHECK (severity IN ('info', 'warning', 'error')),
    issue_code VARCHAR(64) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_data_quality_detected
    ON data_quality_log (detected_at DESC);
CREATE INDEX IF NOT EXISTS idx_data_quality_symbol_date
    ON data_quality_log (stock_code, observation_date DESC);

COMMIT;
