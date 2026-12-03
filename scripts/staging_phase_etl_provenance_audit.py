"""Read-only ETL run provenance audit for October 2026 phase mismatches."""
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
START = "2026-10-01"
END = "2026-10-20"


def dump(cur, title, sql, params=()):
    cur.execute(sql, params)
    rows = cur.fetchall()
    print(f"\n{title} ({len(rows)} rows)")
    for row in rows:
        print("  ", row)


def main():
    url, expected = os.getenv("STAGING_DATABASE_URL"), os.getenv("STAGING_DATABASE_NAME")
    if not url or not expected:
        print("ERROR: STAGING_DATABASE_URL and STAGING_DATABASE_NAME required.")
        return 2
    conn = psycopg2.connect(url)
    try:
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('transaction_read_only')")
            db, ro = cur.fetchone()
            if db != expected or ro != "on":
                print(f"ABORT: db={db}, expected={expected}, read_only={ro}")
                return 2
            print(f"STAGING VERIFIED: {db}; transaction_read_only={ro}")

            dump(cur, "ETL LOG COUNTS BY RUN DATE / PROCESS / STATUS", """
                SELECT run_date, process_name, status, COUNT(*) AS runs,
                       SUM(stocks_total), SUM(stocks_success), SUM(stocks_failed)
                FROM public.etl_log
                WHERE run_date BETWEEN %s AND %s
                GROUP BY run_date, process_name, status
                ORDER BY run_date, process_name, status
            """, (START, END))

            dump(cur, "ALL FULL PIPELINE RUNS IN WINDOW", """
                SELECT run_date, status, stocks_total, stocks_success, stocks_failed,
                       error_message, started_at, finished_at
                FROM public.etl_log
                WHERE process_name = 'full_pipeline'
                  AND run_date BETWEEN %s AND %s
                ORDER BY started_at, run_date
            """, (START, END))

            # Some staging schema revisions do not contain data_source_log.
            # Detect it safely rather than aborting the rest of the audit.
            cur.execute("""
                SELECT EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'data_source_log'
                )
            """)
            has_data_source_log = cur.fetchone()[0]
            if has_data_source_log:
                dump(cur, "DATA SOURCE LOG COUNTS BY REQUESTED DATE", """
                    SELECT requested_for, process_name, source_name, status,
                           COUNT(*) AS records, SUM(records_received),
                           SUM(records_saved), SUM(records_rejected)
                    FROM public.data_source_log
                    WHERE requested_for BETWEEN %s AND %s
                    GROUP BY requested_for, process_name, source_name, status
                    ORDER BY requested_for, process_name, source_name, status
                """, (START, END))
            else:
                print("\\nOPTIONAL AUDIT SKIPPED: public.data_source_log does not exist in this staging schema.")

            dump(cur, "PHASE HISTORY PROVENANCE FOR AFFECTED TICKERS", """
                SELECT stock_code, id, phase, phase_start, phase_end,
                       detected_at, updated_at
                FROM public.phase_history
                WHERE stock_code = ANY(%s)
                  AND phase_start <= %s AND (phase_end IS NULL OR phase_end >= %s)
                ORDER BY stock_code, phase_start, id
            """, (["ACES","BBCA","BMRI","BRPT","GOTO","JSMR","SMGR","TLKM","UNTR"],
                  END, START))

        print("\nAudit complete. SELECT-only; transaction rolled back.")
        return 0
    finally:
        conn.rollback()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
