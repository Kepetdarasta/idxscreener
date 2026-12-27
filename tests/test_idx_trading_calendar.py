import unittest
from datetime import date

from src.data.idx_trading_calendar import (
    CALENDAR_SOURCES,
    get_idx_exchange_day_status,
    list_idx_trading_days,
    require_idx_trading_day,
)


class IdxTradingCalendarTests(unittest.TestCase):
    def test_official_2026_calendar_has_239_trading_days(self):
        days = list_idx_trading_days(2026)
        self.assertEqual(len(days), 239)
        self.assertEqual(days[0], date(2026, 1, 2))
        self.assertEqual(days[-1], date(2026, 12, 30))
        self.assertEqual(CALENDAR_SOURCES[2026]["published_trading_days"], 239)

    def test_2027_calendar_has_241_trading_days(self):
        days = list_idx_trading_days(2027)
        self.assertEqual(len(days), 241)
        self.assertEqual(days[0], date(2027, 1, 4))
        self.assertEqual(days[-1], date(2027, 12, 30))
        self.assertEqual(CALENDAR_SOURCES[2027]["published_trading_days"], 241)

    def test_year_end_closures_and_last_trading_days(self):
        self.assertEqual(
            get_idx_exchange_day_status("2026-12-31")["status"],
            "EXCHANGE_HOLIDAY",
        )
        self.assertTrue(
            get_idx_exchange_day_status("2026-12-30")["is_trading_day"]
        )
        self.assertEqual(
            get_idx_exchange_day_status("2027-12-31")["status"],
            "EXCHANGE_HOLIDAY",
        )

    def test_2027_first_week_is_correctly_classified(self):
        self.assertEqual(
            get_idx_exchange_day_status("2027-01-01")["status"],
            "EXCHANGE_HOLIDAY",
        )
        self.assertTrue(
            get_idx_exchange_day_status("2027-01-04")["is_trading_day"]
        )
        self.assertEqual(
            get_idx_exchange_day_status("2027-01-05")["status"],
            "EXCHANGE_HOLIDAY",
        )
        self.assertTrue(
            get_idx_exchange_day_status("2027-01-06")["is_trading_day"]
        )

    def test_weekend_is_not_a_trading_day(self):
        result = get_idx_exchange_day_status("2026-12-27")
        self.assertEqual(result["status"], "WEEKEND")
        self.assertFalse(result["is_trading_day"])

    def test_holiday_is_rejected_as_expected_date(self):
        with self.assertRaisesRegex(ValueError, "EXCHANGE_HOLIDAY"):
            require_idx_trading_day("2026-12-31")
        with self.assertRaisesRegex(ValueError, "EXCHANGE_HOLIDAY"):
            require_idx_trading_day("2027-01-05")

    def test_weekdays_are_accepted(self):
        self.assertEqual(
            require_idx_trading_day("2026-12-30"),
            date(2026, 12, 30),
        )
        self.assertEqual(
            require_idx_trading_day("2027-01-04"),
            date(2027, 1, 4),
        )

    def test_unknown_calendar_year_fails_closed(self):
        result = get_idx_exchange_day_status("2028-01-03")
        self.assertEqual(result["status"], "UNSUPPORTED_CALENDAR")
        self.assertIsNone(result["is_trading_day"])
        with self.assertRaisesRegex(ValueError, "No reviewed official IDX calendar"):
            require_idx_trading_day("2028-01-03")
        with self.assertRaisesRegex(ValueError, "No reviewed official IDX calendar"):
            list_idx_trading_days(2028)

    def test_invalid_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            get_idx_exchange_day_status("2026/12/30")


if __name__ == "__main__":
    unittest.main()
