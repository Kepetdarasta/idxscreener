# IDX Screener universe readiness checkpoint — 2026-12-27

## Scope

Read-only audit of the integration Preview branch and the dated IDX universe artifacts. No ETL was run, no database writes were performed, and no Production resource was changed.

## Verified source snapshot

- Candidate file: `data/universe/idx_universe_codes_20261219.csv`
- Candidate rows: 945
- Unique candidate codes: 945
- Evidence register: `data/universe/idx_security_evidence_review_register_20261219.csv`
- The dated register records all 945 codes as `ACTIVE_LISTED` in the 2026-12-19 IDX Daftar Saham snapshot.
- All 945 instrument classes remain `REVIEW_REQUIRED`. Directory membership is not proof of ordinary/common-share class and does not independently verify trading/suspension status.
- The 2026-12-19 Daftar Saham source has 945 rows; the 2026-12-18 Stock Summary has 946 rows, with `GOTOM` as the single Stock Summary-only code. GOTOM remains a separate review item.

## Preview master reconciliation

Read-only query on Neon Preview branch `preview/integration/production-candidate-20261227`, using the restricted `hybrid_preview_ro` role:

| Metric | Result |
|---|---:|
| Stock master rows | 45 |
| Active master rows | 45 |
| OHLCV rows | 4,534 |
| Distinct OHLCV stock codes | 45 |
| Latest OHLCV date | 2026-12-18 |
| Latest-date positive-volume rows | 44 |
| Latest-date zero-volume rows | 0 |
| Candidate codes | 945 |
| Candidate/master overlap | 45 |
| Candidate codes not in master | 900 |
| Master codes absent from candidate snapshot | 0 |

The 45 current master codes are all contained in the 945-code candidate snapshot. No candidate is admitted by this audit.

## Admission and screening policy

1. Ordinary-share master admission requires explicit verified common/ordinary-share evidence and independently verified active listing status.
2. Suspension is tracked separately and does not automatically remove an otherwise eligible ordinary share from the master.
3. Daily screening follows Policy A: a stock must have a candle on the exact screening date and volume greater than zero.
4. Zero-volume candles may remain in raw history but do not count as active indicator sessions.
5. Unknown or conflicting security types remain excluded from the verified ordinary-share allowlist.
6. Do not replace the full-universe requirement with a silent LQ45 fallback.

## Build and environment status

- GitHub Application CI for integration commit `dd84400ee10c5bfbcfdadeddfb97b38a7c48354c`: completed successfully.
- Vercel Preview deployment for the same commit: READY.
- Preview data remains dated 2026-12-18; the daily ETL schedule remains paused.
- No Production database write, Production deployment, PR merge, or ETL execution was performed.

## Remaining gates

- Obtain or validate authoritative per-security evidence for ordinary/common-share class and listing status for the 900 remaining candidates.
- Confirm the official data-service field definitions and permitted use before implementing an automated official feed.
- Build and test the verified ordinary-share allowlist importer in an isolated staging workflow; do not mass-import the 945 candidates.
- Resolve the difference between the current 45-code master and the full verified ordinary-share universe.
- Establish fresh OHLCV coverage for the admitted universe before claiming full-universe screening readiness.

## Conclusion

The Preview application and CI are green, but the project is not yet ready to claim full-universe Production readiness. The principal blocker is security-class verification and the resulting 900-code master gap, followed by stale OHLCV coverage. Keep the integration PR in Draft until these gates are resolved.
