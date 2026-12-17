# Neon STAGING Universe Reconciliation — 2026-12-14

## Scope and safety

This report records the read-only GitHub Actions audit for commit
`f980b8fcb938d56eb8fceb7518c5c1c4a024b372`.

- Database identity checked by workflow: `neondb`.
- Connection configured in read-only mode.
- No table data or stock-code list exported in the audit artifacts.
- No INSERT, UPDATE, DELETE, migration, ETL, production access, or deployment was performed.
- Source universe: `data/universe/idx_universe_codes_20261213.csv`.

## Results

| Metric | Result |
|---|---:|
| Source workbook candidates | 944 |
| Distinct source codes | 944 |
| STAGING `public.stocks` rows | 45 |
| Distinct master codes | 45 |
| Source codes already in master | 45 |
| Source codes missing from master | 899 |
| Master codes absent from source | 0 |
| Duplicate master codes among source matches | 0 |
| Master rows missing board metadata | 45 |
| Master rows with OHLCV | 45 |
| Source codes without OHLCV | 899 |
| `daily_ohlcv` rows | 4,359 |
| OHLCV first trade date | 2026-06-22 |
| OHLCV latest trade date | 2026-12-11 |

The 45 master rows were all active. The `stocks` table did not contain a
special-monitoring field in this audited schema snapshot. No board value was
available for any of the 45 rows.

## Interpretation

The STAGING master is not yet a representation of the full 944-code IDX
candidate universe. The 899 missing source codes are a reconciliation gap,
not authorization to import them. The current evidence gate still reports
zero candidates approved as verified ordinary shares and zero candidates
with verified active-listing status.

The source workbook's listing board is metadata only; it does not establish
whether a security is an ordinary share. Likewise, KSEI directory matching
does not establish share class. The three source rows with blank board values
must remain explicitly unresolved rather than being inferred.

## Next safe steps

1. Preserve the 944-code candidate universe and metadata as a source snapshot.
2. Complete issuer/security-level evidence review for ordinary-share class.
3. Verify current listing status separately from trading/suspension status.
4. Resolve the three missing board values from authoritative evidence.
5. Generate and review a new read-only import plan. Do not write to STAGING
   until the allowlist and proposed row counts are explicitly reviewed and
   separately approved.

## Workflow evidence

- Application CI #27: success — Python compile, full unit tests, web lint,
  TypeScript, Next.js production build, and 944-candidate read-only dry run.
- Staging Schema Metadata Audit #122: success — read-only database identity
  and mode checks, schema metadata, aggregate stock-master audit,
  workbook reconciliation, and Shared OHLCV Policy A tests.

Workflow run links:
- https://github.com/Kepetdarasta/idxscreener/actions/runs/49322846475
- https://github.com/Kepetdarasta/idxscreener/actions/runs/49322846442
