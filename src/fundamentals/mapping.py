"""Governed review contract for source-to-canonical financial line-item mappings.

No IDX-specific mapping or accounting equivalence is asserted here. A mapping
cannot be used as approved until a reviewer records evidence and a version.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from .contracts import STATEMENT_TYPES, StatementType

MappingStatus = Literal["PENDING", "APPROVED", "REJECTED", "NOT_MAPPED"]
MAPPING_STATUSES = {"PENDING", "APPROVED", "REJECTED", "NOT_MAPPED"}


def _required(value: str | None, field: str) -> None:
    if value is None or not value.strip():
        raise ValueError(f"{field} is required")


@dataclass(frozen=True)
class SourceLineItemMapping:
    provider: str
    product: str
    statement_type: StatementType
    source_line_item_code: str
    source_line_item_label: str
    mapping_version: str
    status: MappingStatus = "PENDING"
    canonical_line_item_code: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    reviewer_id: str | None = None
    reviewed_at: datetime | None = None
    evidence_ref: str | None = None
    review_note: str | None = None

    def __post_init__(self) -> None:
        for field in (
            "provider",
            "product",
            "source_line_item_code",
            "source_line_item_label",
            "mapping_version",
        ):
            _required(getattr(self, field), field)
        if self.statement_type not in STATEMENT_TYPES:
            raise ValueError("unsupported statement_type")
        if self.status not in MAPPING_STATUSES:
            raise ValueError("unsupported mapping status")
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("effective_to must be on or after effective_from")

        if self.status == "PENDING":
            if any((self.canonical_line_item_code, self.reviewer_id, self.reviewed_at, self.evidence_ref)):
                raise ValueError("PENDING mapping must not contain an approval/review decision")
            return

        _required(self.reviewer_id, "reviewer_id")
        _required(self.evidence_ref, "evidence_ref")
        if self.reviewed_at is None or self.reviewed_at.tzinfo is None or self.reviewed_at.utcoffset() is None:
            raise ValueError("reviewed_at must be timezone-aware")
        if self.status == "APPROVED":
            _required(self.canonical_line_item_code, "canonical_line_item_code")
        elif self.canonical_line_item_code is not None:
            raise ValueError("only APPROVED mappings may carry a canonical line-item code")


def is_mapping_approved_for_period(
    mapping: SourceLineItemMapping,
    period_end: date,
) -> bool:
    """Return whether an approved mapping applies to a report period end date.

    Unreviewed/rejected mappings fail closed. Effective dates are inclusive;
    omitted bounds mean that no bound has been supplied by the source/reviewer.
    """
    if mapping.status != "APPROVED":
        return False
    if mapping.effective_from is not None and period_end < mapping.effective_from:
        return False
    if mapping.effective_to is not None and period_end > mapping.effective_to:
        return False
    return True
