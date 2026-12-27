# IDX Stock Summary parser readiness and release gate — 2026-12-15

## Current implementation

Files added on `chore/staging-schema-audit-workflow`:
- `src/universe/idx_stock_summary.py`: pure parser, row normalizer, and page assembler.
- `tests/test_idx_stock_summary.py`: fixture-based unit tests for valid pages, normalization, pagination, duplicate tickers, missing fields, and incomplete snapshots.

The parser has no HTTP client, no credentials, no database access, no writes, and no classification side effects.

## Validation status

- Files were committed and fetched back from GitHub successfully.
- The parser and test files have not yet been executed by GitHub Actions in a confirmed run.
- The commit's reported Vercel status is pending; Vercel is not the Python unit-test result.
- A live IDX response has not been captured and validated from an authorized source.
- The current tests use synthetic fixtures, not a real IDX export.

Do not mark the parser production-ready or live-source-compatible until the following gates pass.

## Required gates

### Gate 1 — offline unit tests
- Run `python -m unittest tests.test_idx_stock_summary -v` (or the repository's unittest discovery command).
- Run full Application CI, including compile, full unit suite, 944-candidate dry run, lint, typecheck, and Next build.
- Resolve all failures; record the exact successful workflow run URL and commit SHA.

### Gate 2 — official sample validation
Obtain an official IDX Stock Summary export or a response obtained through authorized access. Store a sanitized, non-sensitive fixture under `tests/fixtures/idx_stock_summary/` with source URL, market date, retrieval timestamp, and SHA-256 documented alongside it.

Validate:
- exact key spelling and date format;
- numeric formatting and null/empty conventions;
- actual pagination envelope and total semantics;
- whether `recordsFiltered` equals the total expected universe;
- whether `LastTradingDate` and `DelistingDate` are present, nullable, and semantically documented;
- whether `Remarks` has an official code dictionary;
- whether all pages form one consistent snapshot.

The current parser field contract is provisional until this gate passes.

### Gate 3 — authorized transport
Do not implement or enable live HTTP collection until access is explicitly authorized and stable. Do not bypass Cloudflare, use proxy rotation, imitate browser fingerprints, or evade access controls. Reject HTML challenge pages and unexpected content types.

### Gate 4 — staging-only storage design
Only after Gates 1–3:
- prepare a separate market-observation schema/table;
- use only `STAGING_DATABASE_URL` and existing `IDX_ETL_TARGET=STAGING` protections;
- run metadata-only review and SQL plan first;
- do not modify `stocks` master, instrument class, listing status, listing board, or OHLCV;
- require explicit approval before any staging database write.

### Gate 5 — operational readiness
- add freshness and completeness monitoring;
- fail closed on partial pages, changed totals, duplicate codes, stale source date, and unexpected schema;
- persist source provenance and raw payload hash;
- document licensing/use constraints before displaying or redistributing the data.

## Current release decision

`NOT READY FOR LIVE COLLECTION`.

The parser/test implementation is a development increment only. It is safe to keep in the staging branch because it has no live transport or persistence. The project is not complete until the real official sample is supplied/obtained through authorized access and all validation gates pass.

## Required input to continue

Provide one official IDX Stock Summary Excel/CSV export for a known market date, or confirm that the project has authorized IDX API/data-feed credentials and permitted use for this collector. Do not share secrets in chat; credentials must be configured through the repository's protected secrets interface.
