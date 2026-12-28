# Full Universe Import Dry-Run — 2026-12-28

**Branch:** `feature/full-ordinary-share-universe`  
**Candidate snapshot:** `data/universe/idx_universe_codes_20261219.csv`  
**Evidence register:** `data/universe/idx_security_evidence_review_register_20261219.csv`  
**Metadata:** `data/universe/idx_company_metadata_20261219_reconciled.csv`  
**Execution mode:** offline, deterministic, read-only; no database connection.

## Result

| Metric | Result |
|---|---:|
| Candidate codes | 945 |
| Unique candidate codes | 945 |
| Evidence-register rows | 945 |
| Unique evidence-register codes | 945 |
| Metadata rows | 945 |
| Unique metadata codes | 945 |
| Candidate codes missing from evidence register | 0 |
| Candidate codes missing from metadata | 0 |
| Evidence rows outside candidate list | 0 |
| Duplicate metadata codes | 0 |
| Missing company names | 0 |
| Verified ACTIVE_LISTED evidence | 945 |
| Ordinary-share class VERIFIED | 0 |
| Trading status UNKNOWN | 945 |
| **Dry-run approved ordinary-share rows** | **0** |
| **Dry-run excluded candidates** | **945** |
| Database writes | **0** |

The 945 candidates all have dated roster evidence from the 19 December 2026 IDX Daftar Saham snapshot. This supports roster membership on that snapshot date only. It does not prove ordinary-share class, current status as of 28 December, or trading/suspension status.

The class evidence fields are empty for all 945 rows and every `instrument_type_status` is `REVIEW_REQUIRED`. The fail-closed admission gate therefore correctly approves zero rows. This is not a conclusion that no ordinary shares exist; it means the repository does not yet contain adequate per-security class evidence.

## Exclusion reason

All 945 candidates are excluded because `instrument_type_status=REVIEW_REQUIRED` and no explicit issuer/security-level evidence establishes `ORDINARY_SHARE`. Listing evidence is present but cannot substitute for class evidence. Trading status is independently unknown for all candidates.

No attempt was made to infer class from ticker, issuer name, board, sector, market-index membership, or listed-share counts.

## Metadata discrepancy discovered

The 19 December metadata CSV currently contains this board distribution:

| Board label in metadata CSV | Rows |
|---|---:|
| Pengembangan | 595 |
| Utama | 256 |
| Pemantauan Khusus | 49 |
| Akselerasi | 43 |
| Blank | 2 |
| **Total** | **945** |

However, the existing offline workbook reconciliation document `docs/idx-directory-stock-summary-reconciliation-20261219.md` reports:

| Board label in reconciliation document | Rows |
|---|---:|
| Pengembangan | 602 |
| Utama | 255 |
| Pemantauan Khusus | 43 |
| Akselerasi | 43 |
| Blank | 2 |
| **Total** | **945** |

These totals do not reconcile. The metadata CSV differs by 7 fewer Pengembangan, 1 more Utama, and 6 more Pemantauan Khusus rows. The two blank-board codes in the metadata CSV are BWPT and INKP. Until this discrepancy is traced back to the original workbook rows and normalized labels, board distribution must be treated as unresolved and must not be used as an authoritative aggregate in the application.

The code sets themselves do reconcile: all 945 unique candidate codes have exactly one evidence-register row and one metadata row. This is a board-attribute conflict, not a code-count mismatch.

## Reproducible local dry-run command

```bash
python -m src.universe.review_register \
  --register data/universe/idx_security_evidence_review_register_20261219.csv \
  --metadata data/universe/idx_company_metadata_20261219_reconciled.csv
```

The command validates evidence, constructs the import plan, and prints JSON. It does not connect to PostgreSQL or write to any database.

## Decision

- **Do not import any of the 945 candidates yet.**
- Keep the current 45-stock master unchanged.
- Resolve the board-metadata discrepancy against the original source workbook.
- Start per-security public evidence review for ordinary-share class, preserving unresolved cases.
- Obtain a newer public roster snapshot before any future staging import, because 19 December is not current as of this report date.
- Validate OHLCV source semantics and coverage independently; membership in the master does not imply daily screen eligibility.

## Safety confirmation

No Production or STAGING database was accessed or modified. No ETL, migration, scheduler, merge, deployment, paid data acquisition, or institutional/vendor outreach occurred.
