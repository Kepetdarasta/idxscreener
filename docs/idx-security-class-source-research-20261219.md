# IDX security-class and market-data source research
**Review date:** 2026-12-19  
**Working branch:** `feature/hybrid-preview-foundation`  
**Scope:** public source research and owner-supplied workbook evidence only

## 1. Executive finding

The official IDX `Daftar Saham` roster provides a dated per-code listing-directory basis. The 19 December 2026 owner-supplied workbook has 945 distinct codes, and the new candidate register records `ACTIVE_LISTED` evidence for those 945 codes. It does not identify `ORDINARY_SHARE` versus `PREFERRED_SHARE`, and it does not report whether each security is currently trading or suspended.

The IDX Data Services Catalogue & Pricelist 2027 describes market-data products whose field lists include the missing `Security Type`, `Board Code`, and `Security Status` fields. These products are licensed data products, not an assumption of free public API access.

Therefore:
- The 945 candidate codes now have dated listed-directory evidence.
- Ordinary-share class remains `REVIEW_REQUIRED` for all 945.
- Current trading/suspension state remains a separate, unverified dimension.
- No code is admitted to the ordinary-share allowlist from this research alone.

## 2. Official IDX Daftar Saham roster

Public IDX source:

- URL: https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham
- Page title: `Daftar Saham`
- Visible fields: `Kode`, `Nama Perusahaan`, `Tanggal Pencatatan`, `Saham`, and `Papan Pencatatan`.

The 19 December owner-supplied export provides 945 unique codes and was reconciled into:
- `data/universe/idx_universe_codes_20261219.csv`
- `data/universe/idx_company_metadata_20261219_reconciled.csv`
- `data/universe/idx_security_evidence_review_register_20261219.csv`

Every candidate now has a per-code evidence record for `listing_status=ACTIVE_LISTED`, with publisher, source URL, document title, retrieved/effective date, source reference, and reviewer recorded. This evidence means that the code appears in the dated IDX listed-share directory snapshot. It does not establish:
- ordinary/common versus preferred class;
- whether it was actively traded on a given date;
- whether it is currently suspended or unsuspended;
- a positive-volume daily-screening session.

Special-monitoring board membership is not treated as delisting or suspension evidence. Trading/suspension remains independent of listing status.

The public search index currently exposes a 944-row view of the Daftar Saham page, while the owner-supplied 19 December workbook has 945 unique rows. Do not overwrite or silently reconcile away this dated difference; preserve the supplied workbook snapshot as its own dated source record.

## 3. IDX Data Services Catalogue & Pricelist 2027

The 2027 catalogue identifies data products that could supply missing reference fields.

### IDX Equity Delayed Order

The catalogue describes Stock Data fields including:
- Stock Code and Stock Name
- Security Type
- Sub Sector
- IPO Price and Base Price
- Listed Shares and Tradable Listed Shares
- Shares per Lot
- Remark2 and Weight

Its Stock Summary fields include:
- Stock Code and Board Code
- Previous, Highest, Lowest, Closing Price, and Price Change
- Traded Volume, Traded Value, and Number of Trades
- Opening Price, Best Bid/Offer prices and volumes
- Security Status

This product is the strongest single product candidate to request a sample/data dictionary for the universe and listing/trading-state reference problem.

### IDX Equity Delayed Summary

The catalogue describes Stock Data with Security Type and Listed Shares, and Stock Summary fields including Board Code, prices, volume and value. The listed field set does not include Security Status in that product summary. It may therefore help with security class and board metadata, but cannot be assumed to answer trading/suspension status without a detailed specification.

### IDX Equity EoD products

The catalogue lists the following content under IDX Equity EoD:
- Equity Orderbook Summary
- Broker Statistics
- Index Constituent
- Index Summary
- Recapitulation
- Trading Summary by Investor
- Public Trade Detail

It also lists IDX Equity EoD Recapitulation as Trading Summary by Investor & Recapitulation. These descriptions make the EoD products candidates for broker and investor-activity research, but the public catalogue does not establish that the required foreign-flow-by-stock breakdown is included. Obtain data dictionary and sample files before designing a collector or schema.

## 4. Display, non-display, and distribution constraints

The 2027 catalogue distinguishes:
- Display: IDX data may be displayed through media owned by the licensee and made public in full or limited form.
- Non-Display: the product may only be used internally and must not be displayed publicly.
- Direct and indirect connection routes, including IDX-authorized redistributors.

The IDX Data Services page states that the product catalogue, license fees, and general terms are being adjusted effective 1 January 2027. Do not assume the public HTML workbook, a downloaded export, or a catalogue sample grants permission to scrape, store historically, use non-display in a public dashboard, or redistribute the resulting data.

Before implementation, request written clarification on:
1. permitted use for internal analytics and automated screening;
2. whether data may be stored historically and for how long;
3. whether computed indicators/scores may be shown publicly;
4. whether stock-level broker/investor/foreign aggregates may be shown or redistributed;
5. display vs non-display category and direct vs indirect route;
6. sample payloads, field definitions, units, effective dates, and correction/restatement behavior;
7. applicable 2027 agreement, subscription fees, minimum term, and any reporting requirements.

IDX Data Services contact shown on the official portal: `idxdata@idx.co.id`. This is a source for an inquiry, not an assertion that any license has been granted.

## 5. Security-class cross-check examples

Two public records illustrate why class must be explicit and per instrument:

- IDX's special-monitoring securities page explicitly identifies `CNTB` as Preferred Stock with special notation `X`. CNTB remains recorded as a preferred-share exception and is not present in the 945-code candidate snapshot.
- KSEI's Registered Securities — Shares table includes code `MAMIP` with the description `MAS MURNI INDONESIA Tbk PREFEREN`. This is an explicitly descriptive preferred-share record, not proof that ordinary-looking KSEI entries are common shares. MAMIP is not present in the 945-code candidate snapshot.

A KSEI directory match alone remains insufficient for class. An explicit preferred descriptor can support a preferred-share exception when the relevant instrument and current record are reconciled; absence of the word `PREFEREN` is not proof of ordinary-share class.

## 6. Decision and next engineering steps

1. Retain the 945 dated source candidates and the `ACTIVE_LISTED` directory evidence already recorded.
2. Keep all 945 instrument classes as `REVIEW_REQUIRED` until an explicit instrument-level source field or reviewed issuer evidence is available.
3. Keep trading/suspension status separate from listing status.
4. Request a sanitized sample and complete data dictionary for IDX Equity Delayed Order, especially `Security Type`, `Board Code`, and `Security Status`.
5. Request the EoD sample/data dictionary for Broker Statistics and Trading Summary by Investor; verify whether foreign/non-regular fields exist at the required stock/date granularity.
6. Review 2027 terms and licensing before any network collector, historical retention, public dashboard display, or redistribution.
7. Do not change `DEFAULT_UNIVERSE` from LQ45, write any new master rows, or run ETL until the ordinary-share allowlist is independently approved and a separate write authorization is given.

## 7. Safety boundary

No remote data collector was implemented from these public pages. No ETL was run. No Neon STAGING or Production data was written or migrated. No credentials were changed. PR #3 remains Draft and unmerged.
