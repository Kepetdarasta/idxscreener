# Fundamental Analysis — Source Mapping Governance (2026-12-28)

## Status

This adds an offline governance contract only. It does not define a canonical accounting taxonomy, map any IDX account code, parse IDX files, persist mappings, or enable ingestion.

## Why this layer is separate

An exchange/vendor's line-item code and label must not be treated as equivalent to a familiar accounting concept merely because the wording looks similar. The mapping must be reviewed against the provider's actual dictionary and representative issuer filings. Source codes and labels remain preserved in every financial fact.

## Mapping review states

- `PENDING`: captured for review; no canonical code or reviewer decision is allowed.
- `APPROVED`: canonical code is assigned, with reviewer, timezone-aware review timestamp, and evidence reference.
- `REJECTED`: reviewed and rejected, with reviewer, timestamp, and evidence; no canonical code.
- `NOT_MAPPED`: explicitly reviewed but intentionally left unmapped, with reviewer, timestamp, and evidence; no canonical code.

Each mapping is scoped by provider, product, statement family, source line-item code, and mapping version. Optional effective dates allow source dictionary changes to be versioned rather than silently rewriting historical meaning.

## Guardrails

1. No source code or label is mapped by fuzzy text matching or guessed semantics.
2. No actual IDX mappings are pre-populated without the official dictionary and samples.
3. An unreviewed or rejected mapping cannot be used as a canonical fact.
4. Evidence references must point to the source dictionary, sample record, or reconciled filing used in review.
5. Unit conversions, period derivations, currency conversions, and ratio formulas are separate decisions; this mapping contract does not authorize them.
6. Preserve source labels verbatim for auditability.
7. Mapping version and effective dates must be retained when a provider changes its dictionary.

## Next acceptance gate

When IDX provides its Data Reference dictionary and sample statements:
1. Capture the original field names, codes, labels, units, and report metadata in a sanitized fixture.
2. Create PENDING mapping records for candidate fields.
3. Review each mapping against source documentation and actual issuer filing examples.
4. Record APPROVED, REJECTED, or NOT_MAPPED with evidence.
5. Only approved mappings may feed normalized financial facts; unmapped facts remain available as raw source facts.
6. Reconcile consolidated/parent-only and original/restated reports before any schema or ingestion work.

All tests for this contract are offline. No Neon access, migration, ETL, external feed, subscription, PR merge, or Production deployment is involved.


## Addendum — effective-date enforcement (2026-12-28)

Added `is_mapping_approved_for_period(mapping, period_end)`:
- Only `APPROVED` mappings can be used.
- Optional effective-from/effective-to dates are inclusive.
- Pending, rejected, and not-mapped records always fail closed.
- Tests cover pending/rejected status and periods inside/outside the approved effective range.

This helper is not yet connected to ingestion or persistence; it is the gate that a future source adapter must call before canonicalizing a fact.
