# Full IDX Ordinary-Share Universe Expansion — 2026-12-28

**Working branch:** `feature/full-ordinary-share-universe`  
**Status:** Evidence and implementation work in progress; no database writes.  
**Owner objective:** Expand the screener beyond LQ45 to the full universe of IDX-listed ordinary shares across all listing boards.

## Binding constraints

- Use only public sources accessible without payment, subscription, special credentials, or institutional/vendor outreach.
- Follow published terms, access controls, and rate limits. Public visibility is not automatic permission for unrestricted reuse.
- Do not contact IDX, brokers, vendors, redistributors, or institutions for data or samples.
- Do not infer ordinary-share class from ticker, issuer name, listing board, ISIN, share-count match, or generic directory membership.
- Keep Production database read-only. No schema migration, data write, ETL run, schedule activation, or deployment is part of this work.
- A STAGING import/write still requires separate explicit owner approval.
- Keep Policy A: retain zero-volume history, exclude it from active indicator sessions; daily screening requires an exact-date positive-volume candle.

## Verified starting point

1. The dated IDX Daftar Saham workbook snapshot for 2026-12-19 contains 945 unique candidate codes. The project stores this as `data/universe/idx_universe_codes_20261219.csv` with matching company/board metadata.
2. All 945 have dated ACTIVE_LISTED roster evidence in `data/universe/idx_security_evidence_review_register_20261219.csv`. This evidence establishes membership in that dated roster only; it does not establish ordinary-share class or current trading status.
3. All 945 instrument classes remain REVIEW_REQUIRED. The fail-closed ordinary-share allowlist currently admits none from this evidence register.
4. The 2026-12-18 Stock Summary workbook snapshot contains 946 codes: all 945 Daftar Saham codes plus GOTOM. This is a separate observation and must not be merged silently; GOTOM remains a discrepancy requiring evidence.
5. Listing-board counts in the Daftar Saham snapshot: Pengembangan 602, Utama 255, Pemantauan Khusus 43, Akselerasi 43, and 2 blank (BWPT, INKP). Board is a separate dimension, not a security class.
6. The current Production/Preview master has only 45 stocks. It is not the full universe. Do not change the active master count without an approved staging import and independently verified public evidence.

## Important public-source finding

The official IDX Composite methodology states that its constituent universe includes both ordinary and preferred shares on the Main, New Economy, and Development boards. Therefore, even an IHSG constituent list cannot be used as an ordinary-share-only allowlist. The current source roster also includes a Special Monitoring board category; preserve that category as its own attribute rather than treating it as a class or delisting state.

Public evidence references:
- IDX Composite methodology PDF: https://www.idx.co.id/media/d1lhfxol/3-panduan-indeks-composite.pdf (section 3.1–3.2; explicitly says ordinary and preferred shares are included).
- IDX public Daftar Saham page: https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham
- IDX public Stock Summary page: https://www.idx.co.id/id/data-pasar/data-saham/ringkasan-perdagangan/ringkasan-saham/
- Project's dated offline reconciliation: `docs/idx-directory-stock-summary-reconciliation-20261219.md`.
- Binding admission rule: `docs/ordinary-share-universe-admission-gate-20261214.md`.

## Admission model

Keep these dimensions independent and effective-dated:

- `instrument_class`: ORDINARY_SHARE, PREFERRED_SHARE, NON_SHARE, UNKNOWN.
- `listing_status`: ACTIVE_LISTED, DELISTED, UNKNOWN.
- `trading_status`: TRADING, SUSPENDED, UNKNOWN.
- `listing_board`: source board label, preserved verbatim and separately mapped.
- `daily_screen_eligible`: derived only from exact screening-date positive-volume OHLCV (Policy A).

A suspended but still listed ordinary share remains in the security master; it is not eligible for that day's screen unless its exact-date positive-volume candle exists. A non-share or preferred instrument is never admitted to the ordinary-share universe.

Evidence for class and listing must be separately documented with publisher, exact public URL, document title, retrieval date, effective date, stable identifier/reference, and reviewer. Evidence must be issuer/security-specific and must explicitly distinguish common/ordinary from preferred or other securities. If an issuer has multiple classes, the evidence must identify the listed ticker/security being classified.

## Work phases

### Phase A — source inventory and candidate reconciliation (offline/read-only)
- Preserve dated candidate snapshots and their checksums.
- Reconcile additions/removals between Daftar Saham and Stock Summary snapshots.
- Keep GOTOM and blank-board cases in an exception queue.
- Measure duplicates, missing fields, date mismatch, and source staleness.

### Phase B — public evidence review
- Identify public issuer disclosures and official exchange/regulator documents that explicitly identify the listed security class.
- Review by security code, not just issuer name.
- Do not infer ordinary status from a generic financial statement or an issuer having common stock somewhere in its capital structure; confirm that the ticker/security being admitted represents that ordinary class.
- Record evidence and reviewer decisions in the existing evidence register. Unknown cases stay REVIEW_REQUIRED.
- Use bounded, repeatable batches and retain a per-code evidence trail.

### Phase C — data coverage validation
- Independently verify a public OHLCV source's terms, adjusted/unadjusted price semantics, volume units, corporate-action handling, date semantics, history depth, and null/zero behavior.
- Yahoo persistence remains fail-closed until its contract is accepted. Do not use a 945-code master with incomplete or semantically unverified candles and describe it as a fully screenable universe.
- Build per-code coverage metrics: latest date, positive-volume sessions, history depth, missing sessions, zero-volume rows, and source provenance.

### Phase D — dry-run and staging approval
- Build a reproducible import plan from only verified ordinary + active-listed records.
- Dry-run must report approved, excluded, unresolved, duplicate, and metadata-conflict counts; it must not write.
- Present exact source snapshots, evidence counts, data coverage, and impact before asking for separate STAGING write approval.
- After approval, import in bounded batches to STAGING only; audit row counts, duplicates, exclusions, and daily screen eligibility. Production remains untouched.

### Phase E — user-facing expansion
- Expose the actual count of verified ordinary shares and separately show unresolved candidates.
- Provide per-stock data coverage/freshness. A stock may be in the master but absent from today's screen if no exact-date positive-volume candle exists.
- Expand the default universe only after the verified master and its OHLCV coverage are accepted. Never silently fall back to LQ45 or present a candidate roster as approved coverage.

## Immediate next actions

1. Build a reproducible offline audit report for all 945 candidates and their current evidence state.
2. Inspect the current CLI and dashboard default-universe behavior; clearly distinguish the legacy LQ45 preset from the full-market candidate roster.
3. Add a structured exception queue for blank board, cross-source discrepancy, multi-class issuer, and uncertain listing/class status.
4. Continue public issuer/security evidence review in bounded batches without network scraping that violates terms or any paid/private access.
5. Keep all outputs read-only until an explicit STAGING import approval is given.

## Explicit non-actions

No Production database access/write, no STAGING writes, no ETL, no schema migration, no automatic 945-code import, no Yahoo writer re-enable, no schedule activation, no paid data acquisition, and no institutional/vendor outreach.
