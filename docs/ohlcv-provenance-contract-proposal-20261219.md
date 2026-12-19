# OHLCV provenance and unavailable-field contract proposal
**Status:** design proposal only — not approved for migration or backfill  
**Date:** 2026-12-19  
**Branch:** `feature/hybrid-preview-foundation`

## 1. Why this design is needed

The read-only audit of Neon Preview found that `daily_ohlcv` has no row-level or batch-level provider provenance, volume unit, price-adjustment mode, or value/frequency origin.

The 16 December same-date comparison against the owner-supplied IDX workbook found:
- only 4 of 44 tickers have all four OHLC fields equal;
- Neon/IDX workbook Volume ratios range from 0.1661 to 0.8633 (median 0.4388), not a fixed share/lot conversion;
- all 44 workbook `Nilai / Volume` results fall between the day's low and high, supporting (but not formally defining) workbook Volume as shares for this sample;
- all 44 Neon bars have `value=0` and `frequency=0` while the workbook has positive values for both.

Across the complete 4,447-row Preview table, frequency is zero for every row. Of 2,048 rows with positive value, 1,994 equal `round(close_price × volume)` exactly. This is consistent with a derived proxy estimate for most positive historical values, not a validated official traded-value feed.

The current schema uses `NOT NULL DEFAULT 0` for value and frequency. That collapses at least three different states into one numeric value:
1. a genuine observed zero;
2. the field was not supplied by the provider;
3. an estimate or placeholder was inserted.

The strategy/data layer must not treat these states as equivalent.

## 2. Proposed logical model

Keep `daily_ohlcv` as the canonical date/ticker bar table, but link future rows to an ingestion batch. Store one provenance record per provider request/file snapshot, not just a free-text source label.

### Proposed ingestion batch

| Field | Type | Purpose |
|---|---|---|
| `ingestion_batch_id` | UUID / bigint PK | Stable identity for one source ingestion |
| `provider` | text, required | e.g. `yahoo_finance`, licensed IDX product, authorized redistributor |
| `source_product` | text, nullable | Provider product / feed name |
| `retrieved_at` | timestamptz, required | UTC time the source response/file was received |
| `source_snapshot_date` | date, nullable | Export/file snapshot date, distinct from trade date |
| `source_reference` | text, nullable | File name, endpoint/version or provider request reference |
| `source_payload_hash` | text, nullable | SHA-256 of raw payload where retention is permitted |
| `price_adjustment` | text, required | `adjusted`, `unadjusted`, or `unknown` |
| `volume_unit` | text, required | `shares`, `lots`, or `unknown` |
| `volume_unit_evidence` | text, nullable | Data dictionary/specification reference |
| `contract_version` | text, required | Version of the normalized provider mapping |

A row in `daily_ohlcv` would reference `ingestion_batch_id`. Existing historical rows should retain a null/unknown provenance state; do not guess a provider from current code or the `created_at` timestamp.

### Proposed value and frequency origin

Each observation should distinguish its numeric value from its provenance. A compact option is to add:
- `value_status`: `official`, `estimated`, `unavailable`, `unknown`;
- `frequency_status`: `official`, `unavailable`, `unknown`.

Semantics:
- `official`: copied from an authorized provider field with a documented definition.
- `estimated`: computed by an explicit, versioned formula; not official transaction value/count.
- `unavailable`: the selected source did not supply the field.
- `unknown`: historical provenance cannot be proven.

A future estimate, if needed, should be stored in a separately named derived field such as `estimated_value_close_x_volume`, never silently in the official `value` field.

## 3. Proposed writer behavior

### Yahoo Finance source

- Store source as `yahoo_finance`.
- If the current code path continues to use `auto_adjust=True`, record `price_adjustment=adjusted`; do not call this an unadjusted official IDX candle.
- Keep `volume_unit=unknown` until a provider definition for IDX symbols and the downloaded sample are verified.
- Leave official traded `value` unavailable.
- Leave official transaction `frequency` unavailable.
- Do not compute `value = close × volume` as an implicit replacement.

### Licensed IDX / authorized redistributor source

- Record exact product and version, retrieval time, and permitted source reference.
- Populate traded value and number of trades only after the exact product field definitions and units are documented.
- Record the provider's price basis (raw/adjusted), volume unit, shares-per-lot mapping, and security status where supplied.
- Preserve non-regular and regular market scope separately where the provider defines them; do not merge without a documented rule.

## 4. Migration considerations (not executable yet)

The current database schema declares `value` and `frequency` as `NOT NULL DEFAULT 0`. If the design chooses SQL NULL for unavailable source fields, a migration must:
1. inspect all consumers for assumptions that the fields are non-null;
2. make `value` and `frequency` nullable and remove their default-zero behavior, or otherwise add a fully enforced explicit availability flag;
3. add ingestion-batch/provenance references and status fields;
4. preserve old raw values and tag their origin as unknown unless an audit supports a specific classification;
5. ensure the read-only dashboard and APIs render unavailable separately from true zero;
6. update ETL writes, idempotency/upsert behavior, import/backfill tools, and tests in one coordinated Preview change.

Do not mass-convert the existing `value` or `volume` columns. Do not overwrite old rows simply to fit a new unit declaration.

## 5. Historical treatment proposal

| Existing observation pattern | Proposed status | Automatic rewrite? |
|---|---|---|
| `value=0`, `frequency=0` from an unverified source path | `unknown` until source lineage is proved; may be unavailable for the known current Yahoo writer | No |
| Positive `value` equals `round(close × volume)` | `estimated` only when the historical formula/source is independently confirmed; otherwise `unknown` | No |
| Positive `value` differs from `round(close × volume)` | `unknown` pending source reconciliation | No |
| `frequency=0` across historical rows | `unknown` unless the source is proven not to supply frequency; mark unavailable only when its writer/source is established | No |
| Historical volume without a source dictionary | `volume_unit=unknown` | No |

This avoids retrospectively asserting a provenance fact that was never captured.

## 6. Required tests and acceptance gates

Before implementation:
1. Unit tests for every status and invalid combination.
2. Writer tests proving unavailable fields cannot be silently stored as genuine zero.
3. Upsert tests proving source/adjustment changes cannot silently overwrite differently sourced history.
4. Repository tests proving technical indicators consume an explicitly selected and consistent price/volume contract.
5. API/UI tests proving missing value/frequency is displayed as unavailable, not 0 turnover or 0 transactions.
6. A fixture comparison over multiple tickers and dates, including corporate-action events, against authorized IDX data.
7. A migration dry run and full row-count/value-difference report on a disposable or separately approved Preview clone.

## 7. Approval boundary

This file is only a design proposal. It is not a migration, ETL change, or permission to write to Neon. The existing table, data, credentials, and ETL schedule remain unchanged. Any Preview migration, backfill, or writer activation requires separate explicit approval from the project owner.

Production remains strictly out of scope.
