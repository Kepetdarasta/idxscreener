# IDX Universe source files

This directory stores dated source snapshots and review artifacts used for offline and read-only staging reconciliation.

## Candidate snapshots

- `idx_universe_codes_20261213.csv`: original 944-code candidate snapshot.
- `idx_universe_codes_20261219.csv`: 945-code candidate snapshot from the 19 December 2026 Daftar Saham workbook; it retains all earlier candidates and adds ANDA.

Do not overwrite an older dated candidate snapshot when a newer source is received.

## Metadata and evidence

- `idx_company_metadata_20261213_verified.csv`: original company-name and listing-board metadata snapshot.
- `idx_company_metadata_20261219_reconciled.csv`: reconciled 945-code metadata using the 19 December 2026 directory observations.
- `idx_security_evidence_review_register_20261214.csv`: original 944-candidate evidence register.
- `idx_security_evidence_review_register_20261219.csv`: 945-candidate register. Every code has dated `ACTIVE_LISTED` evidence from the 19 December IDX Daftar Saham roster. All 945 instrument classes remain `REVIEW_REQUIRED`; trading/suspension state is separate and unverified.

The dated IDX Daftar Saham roster supports `ACTIVE_LISTED` membership for the listed codes on the snapshot date. A listing-board label or directory membership does not prove ordinary-share class or trading/suspension status. Do not mass-admit candidates to the ordinary-share master from these files alone.

Keep credentials and database connection strings out of this directory.
