-- Migration 005: enforce at most one active phase per stock.
--
-- TARGET: STAGING DATABASE ONLY.
-- Preflight audit on 2026-12-03 reported:
--   duplicate active phases = 0
--   overlapping phase intervals = 0
--   invalid phase dates = 0
-- This migration is intentionally NOT executed by application code.
-- Apply manually only after confirming the connected database is staging.
--
-- PostgreSQL partial unique index: closed history rows may repeat stock_code,
-- but only one row per stock_code may have phase_end IS NULL.

BEGIN;

CREATE UNIQUE INDEX uq_phase_history_one_active_per_stock
    ON public.phase_history (stock_code)
    WHERE phase_end IS NULL;

COMMIT;

-- Post-migration verification (run separately; read-only):
-- SELECT stock_code, COUNT(*)
-- FROM public.phase_history
-- WHERE phase_end IS NULL
-- GROUP BY stock_code
-- HAVING COUNT(*) > 1;
-- Expected: zero rows.
--
-- Rollback (only if explicitly approved; run separately):
-- DROP INDEX IF EXISTS public.uq_phase_history_one_active_per_stock;
