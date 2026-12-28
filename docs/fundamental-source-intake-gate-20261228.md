# Fundamental Analysis — IDX Data Reference Source Intake Gate

**Status:** Prepared for source acquisition; no IDX source sample or dictionary has been accepted yet.  
**Scope:** Offline intake and acceptance only. This document does not authorize a subscription, external email, credential exchange, database change, ETL, or deployment.

## 1. Objective

Obtain enough authoritative evidence to build a deterministic, auditable adapter for IDX Data Reference financial statements without guessing field meaning, units, reporting periods, consolidation scope, publication time, or correction behavior.

The first deliverable from IDX must be a documented sample package, not a live integration.

## 2. Required source package

Request the following from IDX Data Services or an authorized redistributor:

| Artifact | Minimum required content | Acceptance condition |
|---|---|---|
| Product and delivery specification | Exact product name/SKU, delivery channel, file/API format, update cadence, historical availability | Product and delivery are identified unambiguously |
| Complete field dictionary | Field name, code, label, data type, nullable rules, unit, currency, enumerations, definition | Every field used by the parser has an authoritative definition |
| Statement sample | Sanitized but structurally faithful examples for income statement, balance sheet, and cash flow | Original source field names and nesting/columns preserved |
| Issuer/period metadata | Stock code, issuer identifier if provided, fiscal period start/end, fiscal year, reporting period type | Period semantics and issuer identity are explicit |
| Publication metadata | Filing/publication timestamp, source record ID/version, correction or restatement indicator | Point-in-time availability can be determined from source evidence |
| Consolidation metadata | Consolidated vs parent-only indicator and definition | Scope is explicit and not inferred from statement labels |
| Units and scaling | IDR, IDR thousand/million/billion, shares, per-share, percentage, ratio, negative-value conventions | No unit or scale is guessed |
| Correction/restatement policy | How amended filings, corrected values, superseded versions, and withdrawals are represented | Historical versions can be preserved without silent overwrite |
| Coverage statement | Available issuers, statement families, periods, earliest date, update lag, missing-data behavior | Coverage can be measured and limitations documented |
| Usage and licensing terms | Internal calculations, public display, derived metrics/signals, caching, retention, redistribution, attribution | Written rights explicitly cover the intended application behavior |

## 3. Required sample cases

Ask IDX to provide, where available:

1. One issuer with a normal income statement, balance sheet, and cash flow statement for the same reporting period.
2. One interim report and one full-year report.
3. One issuer with both consolidated and parent-only statements.
4. One amended/restated filing, including a link or identifier to the superseded version.
5. One case containing a genuinely reported zero.
6. One case where a line item is absent, not reported, not applicable, or unavailable, with the source's distinction documented.
7. One example containing negative values and one per-share or percentage field, if those fields exist in the product.

If a requested case does not exist in the product, IDX must state that explicitly; the adapter must not synthesize it.

## 4. Field-to-contract intake register

For each source field, record:

- provider and product;
- exact source field name/code and verbatim label;
- source definition and dictionary version/date;
- statement family;
- source data type and nullability;
- source unit, currency, scale, and sign convention;
- period semantics (quarter-only, cumulative/YTD, annual, or other as explicitly defined);
- publication timestamp semantics and timezone;
- issuer/security identifier semantics;
- consolidation scope;
- restatement/correction/version semantics;
- sample record/document reference;
- proposed canonical field, if any;
- mapping decision: PENDING / APPROVED / REJECTED / NOT_MAPPED;
- reviewer, review timestamp, evidence reference, and effective period for approved mappings.

No canonical code is assigned until the source evidence is reviewed. A source field may remain unmapped and preserved as raw data.

## 5. Parser acceptance gates

A parser must not be implemented against production-shaped data until all applicable gates pass:

- [ ] Product identity and delivery format confirmed.
- [ ] Complete dictionary received and version recorded.
- [ ] Sample files retained in a controlled, access-compliant location.
- [ ] Sample provenance and permission for development/testing documented.
- [ ] All parser-consumed fields have definitions and explicit units.
- [ ] Fiscal period and cumulative-vs-quarter-only semantics confirmed.
- [ ] Publication timestamp and timezone semantics confirmed.
- [ ] Consolidated/parent-only semantics confirmed.
- [ ] Restatement and correction behavior confirmed.
- [ ] Missing, not-reported, not-applicable, and reported-zero behavior confirmed.
- [ ] Mapping review completed with evidence; unapproved fields remain raw/unmapped.
- [ ] Parser fixtures are sanitized without changing structural meaning.
- [ ] Golden tests reconcile parsed values to the supplied source sample.
- [ ] Invalid, unknown, or changed source fields fail closed and are surfaced for review.

## 6. Canonicalization and calculation gates

After parser acceptance, but before any ratio is exposed:

- Preserve raw source values, labels, codes, units, product version, and source references.
- Normalize numeric values with Decimal; never silently round or coerce missing values to zero.
- Keep parent-only and consolidated facts distinct.
- Keep original and restated facts versioned; do not use a latest-row-wins overwrite.
- Convert cumulative YTD figures into quarter-only values only under a documented, tested derivation rule.
- Define each ratio with numerator, denominator, statement periods, consolidation scope, currency/unit compatibility, negative/zero handling, and missing-data behavior.
- Require publication-time point-in-time checks for historical screens and backtests.
- Test that a restatement published after an historical cutoff cannot change the earlier as-of result.

## 7. Database and deployment boundary

The next stages are deliberately separate approvals:

1. **Source review:** offline fixtures and tests only.
2. **Schema proposal:** migration files and review; no execution.
3. **STAGING migration dry-run:** requires explicit approval before any database operation.
4. **STAGING ingestion/backfill:** requires separate explicit approval and bounded sample scope.
5. **Production:** requires complete module and system readiness review plus explicit owner approval.

No credential, schema, ETL, or database write is authorized by this checklist.

## 8. Current blockers and next action

Current implementation already provides:
- immutable source provenance and financial fact contracts;
- explicit reported-vs-missing status;
- source mapping review states and effective-date enforcement;
- publication-time point-in-time availability guard.

Still missing:
- official IDX Data Reference dictionary and sample payloads;
- written permission to use samples for development/testing;
- written usage rights for internal calculations and intended public display of derived outputs;
- confirmed units, period semantics, consolidation, and correction/restatement rules.

**Next action:** request the complete sample package and written licensing clarification from IDX Data Services. Until it is received and reviewed, do not invent an IDX parser, accounting taxonomy, ratio formula, or database schema.
