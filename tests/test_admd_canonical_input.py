import unittest
from unittest.mock import patch

import pandas as pd

from src.signals import screener


def frame():
    return pd.DataFrame(
        {
            "Open": [10.0, 90.0, 12.0],
            "High": [11.0, 99.0, 13.0],
            "Low": [9.0, 80.0, 11.0],
            "Close": [10.5, 95.0, 12.5],
            "Volume": [100.0, 0.0, 120.0],
        },
        index=pd.to_datetime(["2026-12-14", "2026-12-15", "2026-12-16"]),
    )


class AdmdCanonicalInputTests(unittest.TestCase):
    def test_run_all_uses_supplied_ohlcv_and_policy_a_without_provider_fallback(self):
        observed = {}

        def fake_detector(data):
            observed.update(data)
            return pd.DataFrame([{
                "ticker": "AALI",
                "signal": "Akumulasi",
                "strength": 8.0,
                "close": float(data["AALI"]["Close"].iloc[-1]),
            }])

        with (
            patch.object(screener, "SIGNAL_FUNCS", {"Akumulasi": fake_detector}),
            patch.object(screener.risk_manager, "attach_trade_setup", side_effect=lambda df, bars: df),
            patch(
                "src.data.ohlcv_repository.fetch_ohlcv_batch",
                side_effect=AssertionError("must not fall back to Yahoo when OHLCV is supplied"),
            ),
        ):
            result = screener.run_all(
                tickers=["AALI"],
                save_output=False,
                as_of_date="2026-12-16",
                ohlcv={"AALI": frame()},
            )

        self.assertEqual(len(result), 1)
        self.assertEqual(result.iloc[0]["close"], 12.5)
        self.assertEqual(list(observed["AALI"].index), [
            pd.Timestamp("2026-12-14"),
            pd.Timestamp("2026-12-16"),
        ])

    def test_supplied_empty_batch_does_not_fall_back_to_yahoo(self):
        with patch(
            "src.data.ohlcv_repository.fetch_ohlcv_batch",
            side_effect=AssertionError("empty supplied batch must not trigger provider fallback"),
        ):
            result = screener.run_all(
                tickers=["AALI"],
                save_output=False,
                as_of_date="2026-12-16",
                ohlcv={},
            )
        self.assertTrue(result.empty)


if __name__ == "__main__":
    unittest.main()
