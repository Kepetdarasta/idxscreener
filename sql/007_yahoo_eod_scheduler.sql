-- 007: Add provenance and resumable state for the 18:00 WIB Yahoo EOD scheduler.
-- Additive only; the job-state table is scoped to this database branch.
BEGIN;

ALTER TABLE public.stocks
    ADD COLUMN IF NOT EXISTS instrument_type_source_url text,
    ADD COLUMN IF NOT EXISTS instrument_type_snapshot_date date,
    ADD COLUMN IF NOT EXISTS instrument_type_evidence_reference text;

CREATE TABLE IF NOT EXISTS public.etl_job_state (
    process_name varchar(50) NOT NULL,
    run_date date NOT NULL,
    cursor_position integer NOT NULL DEFAULT 0,
    total_stocks integer NOT NULL DEFAULT 0,
    status varchar(20) NOT NULL DEFAULT 'running',
    lease_until timestamptz,
    last_error text,
    started_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    PRIMARY KEY (process_name, run_date),
    CONSTRAINT etl_job_state_cursor_nonnegative CHECK (cursor_position >= 0),
    CONSTRAINT etl_job_state_total_nonnegative CHECK (total_stocks >= 0),
    CONSTRAINT etl_job_state_status_check CHECK (status IN ('running', 'completed', 'failed'))
);

CREATE INDEX IF NOT EXISTS idx_etl_job_state_status
    ON public.etl_job_state (status, run_date DESC);

COMMENT ON TABLE public.etl_job_state IS
    'Resumable cursor/lease state for the Yahoo EOD job. A weekday run starts at 18:00 WIB and processes small ticker batches to stay within serverless execution limits.';

COMMIT;
