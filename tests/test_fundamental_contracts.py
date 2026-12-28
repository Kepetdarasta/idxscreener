import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from src.fundamentals.contracts import (
    FinancialSourceProvenance,
    FinancialStatementFact,
    is_reported_fact_available_as_of,
)


def provenance():
    return FinancialSourceProvenance(
        provider="fixture-provider",
        product="fixture-financial-statements",
        retrieved_at=datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
        publication_at=datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc),
        source_record_ref="fixture:issuer:period:item",
    )


def fact(**overrides):
    values = dict(
        stock_code="bbca",
        statement_type="INCOME_STATEMENT",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 9, 30),
        period_type="NINE_MONTH",
        fiscal_year=2026,
        line_item_code="REVENUE",
        line_item_label="Revenue",
        fact_status="REPORTED",
        value=Decimal("0"),
        value_unit="CURRENCY",
        currency="IDR",
        raw_value="0",
        raw_unit="IDR million",
        consolidation_scope="CONSOLIDATED",
        restatement_status="ORIGINAL",
        provenance=provenance(),
    )
    values.update(overrides)
    return FinancialStatementFact(**values)


class FinancialStatementContractTests(unittest.TestCase):
    def test_normalizes_stock_code_and_preserves_reported_zero(self):
        row = fact()
        self.assertEqual(row.stock_code, "BBCA")
        self.assertEqual(row.value, Decimal("0"))
        self.assertEqual(row.fact_status, "REPORTED")

    def test_unavailable_is_not_numeric_zero(self):
        row = fact(fact_status="UNAVAILABLE", value=None)
        self.assertIsNone(row.value)
        with self.assertRaisesRegex(ValueError, "must not carry"):
            fact(fact_status="UNAVAILABLE", value=Decimal("0"))

    def test_not_reported_is_not_numeric_zero(self):
        row = fact(fact_status="NOT_REPORTED", value=None)
        self.assertIsNone(row.value)

    def test_reported_fact_requires_value(self):
        with self.assertRaisesRegex(ValueError, "requires a numeric value"):
            fact(value=None)

    def test_rejects_naive_retrieval_timestamp(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            FinancialSourceProvenance(
                provider="fixture",
                product="fixture",
                retrieved_at=datetime(2026, 12, 27, 10, 0),
            )

    def test_rejects_period_end_before_start(self):
        with self.assertRaisesRegex(ValueError, "period_end"):
            fact(period_start=date(2026, 10, 1), period_end=date(2026, 9, 30))

    def test_currency_fact_requires_currency_code(self):
        with self.assertRaisesRegex(ValueError, "currency code"):
            fact(currency=None)

    def test_point_in_time_fact_is_available_at_publication_cutoff(self):
        row = fact()
        cutoff = datetime(2026, 12, 26, 8, 0, tzinfo=timezone.utc)
        self.assertTrue(is_reported_fact_available_as_of(row, cutoff))

    def test_point_in_time_fact_is_not_available_before_publication(self):
        row = fact()
        cutoff = datetime(2026, 12, 26, 7, 59, tzinfo=timezone.utc)
        self.assertFalse(is_reported_fact_available_as_of(row, cutoff))

    def test_missing_publication_timestamp_fails_closed(self):
        row = fact(provenance=FinancialSourceProvenance(
            provider="fixture-provider",
            product="fixture-financial-statements",
            retrieved_at=datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
        ))
        cutoff = datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc)
        self.assertFalse(is_reported_fact_available_as_of(row, cutoff))

    def test_non_reported_fact_is_not_available_as_numeric_fact(self):
        row = fact(fact_status="UNAVAILABLE", value=None)
        cutoff = datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc)
        self.assertFalse(is_reported_fact_available_as_of(row, cutoff))

    def test_point_in_time_cutoff_must_be_timezone_aware(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            is_reported_fact_available_as_of(fact(), datetime(2026, 12, 28, 0, 0))

    def test_preserves_consolidation_and_restatement_dimensions(self):
        row = fact(consolidation_scope="PARENT_ONLY", restatement_status="RESTATED")
        self.assertEqual(row.consolidation_scope, "PARENT_ONLY")
        self.assertEqual(row.restatement_status, "RESTATED")


if __name__ == "__main__":
    unittest.main()
