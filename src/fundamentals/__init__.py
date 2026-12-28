"""Canonical financial statement data contracts and mapping governance.

No source adapter, database persistence, or valuation formula is enabled yet.
"""

from .contracts import (
    FinancialSourceProvenance,
    FinancialStatementFact,
    is_reported_fact_available_as_of,
)
from .mapping import SourceLineItemMapping, is_mapping_approved_for_period

__all__ = [
    "FinancialSourceProvenance",
    "FinancialStatementFact",
    "is_reported_fact_available_as_of",
    "SourceLineItemMapping",
    "is_mapping_approved_for_period",
]
