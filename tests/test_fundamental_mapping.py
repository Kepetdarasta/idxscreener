import unittest
from datetime import date, datetime, timezone

from src.fundamentals.mapping import (\n    SourceLineItemMapping,\n    is_mapping_approved_for_period,\n)


def mapping(**overrides):
    values = dict(
        provider="sample-provider",
        product="sample-financial-statements",
        statement_type="INCOME_STATEMENT",
        source_line_item_code="SRC_001",
        source_line_item_label="Source label, preserved verbatim",
        mapping_version="review-1",
    )
    values.update(overrides)
    return SourceLineItemMapping(**values)


class SourceLineItemMappingTests(unittest.TestCase):
    def test_new_mapping_is_pending_and_has_no_canonical_guess(self):
        row = mapping()
        self.assertEqual(row.status, "PENDING")
        self.assertIsNone(row.canonical_line_item_code)

    def test_approved_mapping_requires_reviewer_timestamp_and_evidence(self):
        row = mapping(
            status="APPROVED",
            canonical_line_item_code="CANONICAL_REVENUE",
            reviewer_id="reviewer-1",
            reviewed_at=datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc),
            evidence_ref="fixture:statement:line-001",
        )
        self.assertEqual(row.canonical_line_item_code, "CANONICAL_REVENUE")

    def test_approved_mapping_without_evidence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "evidence_ref"):
            mapping(
                status="APPROVED",
                canonical_line_item_code="CANONICAL_REVENUE",
                reviewer_id="reviewer-1",
                reviewed_at=datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc),
            )

    def test_pending_mapping_cannot_contain_canonical_guess(self):
        with self.assertRaisesRegex(ValueError, "PENDING"):
            mapping(canonical_line_item_code="CANONICAL_REVENUE")

    def test_rejected_mapping_cannot_have_canonical_code(self):
        with self.assertRaisesRegex(ValueError, "only APPROVED"):
            mapping(
                status="REJECTED",
                canonical_line_item_code="CANONICAL_REVENUE",
                reviewer_id="reviewer-1",
                reviewed_at=datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc),
                evidence_ref="fixture:statement:line-001",
            )

    def test_review_timestamp_must_be_timezone_aware(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            mapping(
                status="NOT_MAPPED",
                reviewer_id="reviewer-1",
                reviewed_at=datetime(2026, 12, 28, 0, 0),
                evidence_ref="fixture:statement:line-001",
            )

    def test_effective_date_range_must_be_valid(self):
        with self.assertRaisesRegex(ValueError, "effective_to"):
            mapping(
                effective_from=date(2026, 12, 31),
                effective_to=date(2026, 1, 1),
            )

    def test_pending_mapping_is_never_usable(self):
        self.assertFalse(is_mapping_approved_for_period(mapping(), date(2026, 9, 30)))

    def test_approved_mapping_is_usable_inside_effective_dates(self):
        row = mapping(
            status="APPROVED",
            canonical_line_item_code="CANONICAL_REVENUE",
            reviewer_id="reviewer-1",
            reviewed_at=datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc),
            evidence_ref="fixture:statement:line-001",
            effective_from=date(2026, 1, 1),
            effective_to=date(2026, 12, 31),
        )
        self.assertTrue(is_mapping_approved_for_period(row, date(2026, 9, 30)))

    def test_approved_mapping_outside_effective_dates_is_not_usable(self):
        row = mapping(
            status="APPROVED",
            canonical_line_item_code="CANONICAL_REVENUE",
            reviewer_id="reviewer-1",
            reviewed_at=datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc),
            evidence_ref="fixture:statement:line-001",
            effective_from=date(2026, 7, 1),
            effective_to=date(2026, 12, 31),
        )
        self.assertFalse(is_mapping_approved_for_period(row, date(2026, 3, 31)))

    def test_rejected_mapping_is_never_usable(self):
        row = mapping(
            status="REJECTED",
            reviewer_id="reviewer-1",
            reviewed_at=datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc),
            evidence_ref="fixture:statement:line-001",
        )
        self.assertFalse(is_mapping_approved_for_period(row, date(2026, 9, 30)))

    def test_source_label_is_preserved(self):
        row = mapping(source_line_item_label="  Exact source wording  ")
        self.assertEqual(row.source_line_item_label, "  Exact source wording  ")


if __name__ == "__main__":
    unittest.main()
