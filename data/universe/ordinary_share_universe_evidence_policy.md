# IDX ordinary-share universe evidence policy

Snapshot under review: 2026-12-19 (945 candidate stock codes).

## Sources
- IDX official Daftar Saham: https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham
- IDX official New Listing Information: https://www.idx.id/en/market-data/statistical-reports/new-listing-information/
- IDX listing activities identify ANDA as listed on 2026-12-15 on the Development Board.
- The issuer/security exception register identifies CNTB as preferred stock; CNTB is not in the 945-code 2026-12-19 candidate snapshot.

## Admission rules
- Candidate set is the official IDX Daftar Saham snapshot reconciled to the owner-provided 2026-12-19 workbook.
- ANDA is the single addition compared with the 944-code 2026-12-13 snapshot; it is supported by the official IDX new-listing record dated 2026-12-15.
- Preferred/non-share exceptions are excluded. The currently documented preferred-share exception CNTB is absent from this universe.
- Listing membership and security class are separate evidence fields. The review register records the source, code identifier, effective date, and reviewer for each candidate.
- Suspended trading status is not inferred from the listing list and remains UNKNOWN until a separate trading-status source is verified. A listed ordinary share remains in the master even while suspended.
- "Pemantauan Khusus" is stored as a special-monitoring flag, not as a listing board. Main, Development, New Economy, and Acceleration are normalized to stable board codes.
- Missing listing-board metadata is retained as NULL rather than guessed.

## Scope and limitations
- This is a free/public-source workflow. It does not use paid market-data services or private vendor feeds.
- The IDX Daftar Saham page is a listing universe source; it does not provide a separate per-security live trading-status feed in this snapshot.
- Yahoo volume was separately reconciled to the public IDX Stock Summary for AADI, AALI, and ACES on 2026-11-20. See `data/validation/yahoo_volume_unit_validation_20261229.csv`.
