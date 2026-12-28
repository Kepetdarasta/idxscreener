"""Canonical, source-neutral contracts for issuer financial statement facts.

This module validates shape and provenance only. It does not infer IDX field
mappings, accounting semantics, currency/unit conversions, or valuation ratios.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

StatementType = Literal["INCOME_STATEMENT", "BALANCE_SHEET", "CASH_FLOW"]
PeriodType = Literal["QUARTER", "HALF_YEAR", "NINE_MONTH", "ANNUAL", "UNKNOWN"]
ConsolidationScope = Literal["CONSOLIDATED", "PARENT_ONLY", "UNKNOWN"]
RestatementStatus = Literal["ORIGINAL", "RESTATED", "UNKNOWN"]
FactStatus = Literal["REPORTED", "NOT_REPORTED", "UNAVAILABLE", "NOT_APPLICABLE"]
ValueUnit = Literal["CURRENCY", "SHARES", "PER_SHARE", "PERCENT", "RATIO", "UNKNOWN"]

STATEMENT_TYPES = {"INCOME_STATEMENT", "BALANCE_SHEET", "CASH_FLOW"}
PERIOD_TYPES = {"QUARTER", "HALF_YEAR", "NINE_MONTH", "ANNUAL", "UNKNOWN"}
CONSOLIDATION_SCOPES = {"CONSOLIDATED", "PARENT_ONLY", "UNKNOWN"}
RESTATEMENT_STATUSES = {"ORIGINAL", "RESTATED", "UNKNOWN"}
FACT_STATUSES = {"REPORTED", "NOT_REPORTED", "UNAVAILABLE", "NOT_APPLICABLE"}
VALUE_UNITS = {"CURRENCY", "SHARES", "PER_SHARE", "PERCENT", "RATIO", "UNKNOWN"}


def _aware(value: datetime, field: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")


@dataclass(frozen=True)
class FinancialSourceProvenance:
    provider: str
    product: str
    retrieved_at: datetime
    publication_at: datetime | None = None
    source_record_ref: str | None = None
    source_document_url: str | None = None
    source_version: str | None = None

    def __post_init__(self) -> None:
        if not self.provider.strip():
            raise ValueError("provider is required")
        if not self.product.strip():
            raise ValueError("product is required")
        _aware(self.retrieved_at, "retrieved_at")
        if self.publication_at is not None:
            _aware(self.publication_at, "publication_at")
        if self.source_document_url and not self.source_document_url.startswith("https://"):
            raise ValueError("source_document_url must use HTTPS")


@dataclass(frozen=True)
class FinancialStatementFact:
    stock_code: str
    statement_type: StatementType
    period_start: date
    period_end: date
    period_type: PeriodType
    fiscal_year: int
    line_item_code: str
    line_item_label: str
    fact_status: FactStatus
    value: Decimal | None
    value_unit: ValueUnit
    currency: str | None
    raw_value: str | None
    raw_unit: str | None
    consolidation_scope: ConsolidationScope
    restatement_status: RestatementStatus
    provenance: FinancialSourceProvenance

    def __post_init__(self) -> None:
        code = self.stock_code.strip().upper()
        if not code:
            raise ValueError("stock_code is required")
        object.__setattr__(self, "stock_code", code)
        if self.statement_type not in STATEMENT_TYPES:
            raise ValueError("unsupported statement_type")
        if self.period_type not in PERIOD_TYPES:
            raise ValueError("unsupported period_type")
        if self.period_end < self.period_start:
            raise ValueError("period_end must be on or after period_start")
        if self.fiscal_year < 1900 or self.fiscal_year > 2200:
            raise ValueError("fiscal_year is outside the supported range")
        if not self.line_item_code.strip():
            raise ValueError("line_item_code is required")
        if not self.line_item_label.strip():
            raise ValueError("line_item_label is required")
        if self.fact_status not in FACT_STATUSES:
            raise ValueError("unsupported fact_status")
        if self.value_unit not in VALUE_UNITS:
            raise ValueError("unsupported value_unit")
        if self.consolidation_scope not in CONSOLIDATION_SCOPES:
            raise ValueError("unsupported consolidation_scope")
        if self.restatement_status not in RESTATEMENT_STATUSES:
            raise ValueError("unsupported restatement_status")
        if self.fact_status == "REPORTED":
            if self.value is None:
                raise ValueError("REPORTED fact requires a numeric value; zero is valid")
            try:
                normalized = self.value if isinstance(self.value, Decimal) else Decimal(str(self.value))
            except (InvalidOperation, ValueError):
                raise ValueError("value must be a finite decimal") from None
            if not normalized.is_finite():
                raise ValueError("value must be a finite decimal")
            object.__setattr__(self, "value", normalized)
        elif self.value is not None:
            raise ValueError("non-REPORTED fact must not carry a numeric value")
        if self.value_unit == "CURRENCY" and not (self.currency or "").strip():
            raise ValueError("CURRENCY facts require an explicit currency code")
        if self.value_unit != "CURRENCY" and self.currency is not None and not self.currency.strip():
            raise ValueError("currency must be omitted or non-empty")


def is_reported_fact_available_as_of(fact: FinancialStatementFact, as_of: datetime) -> bool:
    """Return whether a reported numeric fact was public by an aware cutoff.

    Facts without a publication timestamp fail closed. Retrieval time is not
    substituted for publication time, because data ingestion may happen later
    and using retrieval time can introduce historical look-ahead bias.
    """
    _aware(as_of, "as_of")
    if fact.fact_status != "REPORTED" or fact.value is None:
        return False
    publication_at = fact.provenance.publication_at
    if publication_at is None:
        return False
    return publication_at <= as_of
