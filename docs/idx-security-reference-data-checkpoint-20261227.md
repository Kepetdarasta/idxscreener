# IDX security reference data — field and entitlement checkpoint

**Review date:** 2026-12-27  
**Working branch:** `integration/production-candidate-20261227`  
**Scope:** Public-source review only. No database access or writes, no ETL, no merge, no deployment.

## Executive finding

The official IDX 2027 Data Services Catalogue explicitly lists the following fields in its equity market-data products:

- **Stock Data:** Stock Code, Stock Name, **Security Type**, Sub Sector, IPO Price, Base Price, Listed Shares, Tradable Listed Shares, Shares per Lot, Remark2, Weight.
- **Stock Summary:** Stock Code, **Board Code**, previous/high/low/closing price, price change, volume/value/trade count, opening price, bid/offer fields, and **Security Status**.

Source: IDX Data Services Catalogue & Pricelist 2027, equity delayed order product, page 5:
https://www.idx.id/media/zmopzq1r/idx-data-services-catalogue-pricelist-2027_compressed.pdf

The official IDX Data Services page describes direct connection (data obtained directly from IDX under an IDX Data Services agreement) and indirect connection (data obtained through an IDX-authorized redistributor, requiring the applicable IDX and redistributor agreements):
https://www.idx.id/en/products/idx-data-services/

IDX's public data-services page also identifies other listed securities beyond shares, including HMETD, warrants, structured warrants, ETFs, DIRE, DINFRA, and derivatives:
https://www.idx.id/en/products/idx-data-services/

IDX's product information identifies Listed Investment Product as sector Z. This is useful as a warning that an IDX-listed code or listed-product sector is not automatically an ordinary operating-company share; sector classification is not a substitute for an instrument-level Security Type value:
https://www.idx.id/en/products/stocks/

## What this evidence establishes

1. IDX has official market-data products whose stated schema includes Security Type, Board Code, and Security Status.
2. The catalogue identifies fields but does **not** publish the allowed values/enumerations or the mapping rules for these fields.
3. The public catalogue does not establish the historical/effective-date semantics, stable security identifiers, update frequency, backfill, or programmatic delivery schema.
4. The existence of these fields does not itself grant permission to download, persist, transform, display, redistribute, or commercially reuse the data.
5. The official IDX public pages distinguish ordinary share products from other listed investment products/securities, reinforcing that directory membership alone is insufficient to approve a code as an ordinary share.

## Required evidence from IDX or an IDX-authorized redistributor

Before building a production adapter or changing the admission gate, obtain written answers and a sample payload for:

1. **Security Type**
   - Full allowed-value/code list and descriptions.
   - Explicit mapping for ordinary/common shares, preferred shares, ETF, REIT/DIRE, DINFRA, warrants, rights/HMETD, structured warrants, depositary receipts/SPEI, bonds, derivatives, and any other instrument classes.
   - Whether the value identifies the listed instrument itself or the issuer's general security family.
2. **Security Status**
   - Full allowed-value/code list and definitions.
   - Distinction between active listing, suspension, temporary halt, delisting, and other statuses.
   - Effective date/time and whether the status is point-in-time or a current snapshot.
3. **Board Code**
   - Full allowed-value/code list and mapping to Main, Development, New Economy, Acceleration, Special Monitoring, and any future board categories.
   - Effective-date semantics and treatment of board transfers.
4. **Identity and lifecycle**
   - Stable security identifier (preferably ISIN plus exchange code), ticker/code changes, corporate actions, delisting/relisting, and effective-from/effective-to timestamps.
5. **Delivery and completeness**
   - Sample Stock Data and Stock Summary records, exact file/API format, encoding, field types, null conventions, update frequency, publication time, historical backfill, and correction/revision policy.
6. **Data-use rights**
   - Written confirmation of rights to retain raw source data, normalize it, calculate derived indicators, display results to the account owner, and redistribute or commercially expose any source or derived data.
   - Applicable license tier, display/non-display category, and redistribution restrictions.

Official IDX contact shown in the catalogue: **idxdata@idx.co.id**.

## Admission and implementation policy — unchanged

- Do not infer ordinary-share class from ticker format, issuer name, listing board, sector, directory presence, shares outstanding, ISIN presence alone, or an aggregate Common/Other count.
- Do not treat Security Status as instrument type; these are separate dimensions.
- Do not treat trading suspension as delisting. A suspended but still-listed ordinary share remains in the master; daily screening eligibility is separate.
- Unknown, unmapped, stale, or conflicting source values must fail closed to `UNKNOWN` / `REVIEW_REQUIRED`.
- Keep source payload, retrieval timestamp, effective date, source document/version, and checksum for auditability.
- Run the existing read-only evidence validator and import-plan dry-run after an explicit mapping has been reviewed.
- No automatic import of the 945-code candidate snapshot. No database write is authorized by this checkpoint.

## Next implementation step

Prepare a vendor-neutral, versioned reference-data adapter only after receiving the field dictionary and a sample payload. The adapter should preserve raw values, apply a reviewed explicit mapping, emit `UNKNOWN` for any unmapped value, and produce a deterministic review report. It must not write to Neon or change the ordinary-share allowlist.
