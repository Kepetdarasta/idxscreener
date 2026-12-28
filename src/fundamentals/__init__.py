"""Canonical financial statement data contracts and mapping governance.

No source adapter, database persistence, or valuation formula is enabled yet.
"""

from .contracts import (\n    FinancialSourceProvenance,\n    FinancialStatementFact,\n    is_reported_fact_available_as_of,\n)
from .mapping import SourceLineItemMapping

__all__ = [
    "FinancialSourceProvenance",
    "FinancialStatementFact",\n    "is_reported_fact_available_as_of",
    "SourceLineItemMapping",
]
