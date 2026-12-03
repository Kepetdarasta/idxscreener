"""Manual staging smoke test for liquidity ticker retrieval.

This file is intentionally safe to import during pytest collection.
Run explicitly with: python test_liquidity.py
"""
from etl_pipeline import get_conn
from src.data_fetcher.liquidity import get_liquid_tickers


def main() -> int:
    conn = get_conn()
    try:
        tickers = get_liquid_tickers(
            conn, top_n=45, window_days=20, min_days_required=10
        )
        print(f"{len(tickers)} saham likuid:")
        print(tickers)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
