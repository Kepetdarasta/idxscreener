"""Canonical financial statement data contracts and mapping governance.

No source adapter, database persistence, or valuation formula is enabled yet.
"""

from .contracts import FinancialSourceProvenance, FinancialStatementFact
from .mapping import SourceLineItemMapping

__all__ = [
    "FinancialSourceProvenance",
    "FinancialStatementFact",
    "SourceLineItemMapping",
]
