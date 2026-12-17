# IDX–KSEI Candidate Reconciliation Report — 2026-12-14

## Execution

- Workflow: IDX-KSEI Candidate Reconciliation
- Run ID: 49197362769
- Result: success
- Branch: chore/staging-schema-audit-workflow
- Commit: 8559d2baa6509767bb25d9174d9e1f298796afd4
- Captured at: 2026-12-14T02:17:37.071141+00:00
- Source: https://web.ksei.co.id/services/registered-securities/shares?setLocale=en-US
- Source content type: text/html; charset=UTF-8

## Results

| Metric | Count |
|---|---:|
| IDX candidate codes | 944 |
| KSEI registered-shares directory rows captured | 984 |
| IDX candidates matched in KSEI Shares directory | 942 |
| IDX candidates not found in KSEI Shares directory | 2 |
| Ordinary/common shares verified by this reconciliation | 0 |

Unmatched candidate codes:
- AMAN
- PRIM

## Interpretation

A match confirms only that the code appears in KSEI's Registered Securities — Shares directory as captured at the execution time. It does not distinguish ordinary/common shares from preferred shares. Therefore all 942 matched candidates remain `SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN`, with `ordinary_share_verified=false`.

The two unmatched candidates remain `REVIEW_REQUIRED`. Absence from this KSEI directory snapshot is not proof of delisting, non-share status, or ineligibility.

## Next gates

1. Obtain authoritative, issuer-specific evidence that distinguishes ordinary/common shares from preferred shares. A general company profile or share-count field is not sufficient.
2. Independently validate listing/suspension/delisting status as of the intended screening date.
3. Keep all 944 candidates outside the production universe until a reviewed allowlist is created.
4. Only after review, prepare a separate dry-run import to Neon STAGING. No import is authorized by this report.

## Safety

This workflow accessed the public KSEI website and the repository CSV only. It did not connect to Neon, write to any database, run ETL, or modify production.
