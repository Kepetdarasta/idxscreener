# IDX Security Classification Evidence Policy

Status: design policy; no database writes
Scope: candidate universe sourced from the IDX listed-company directory workbook dated 2026-12-13.

## Why this gate exists

The IDX public "Daftar Saham" directory provides issuer code, company name, listing date, number of shares, and listing board. Its "Saham" column is a share-count field; it is not an instrument-type classification. A directory row therefore does not, by itself, prove that the listed security is an ordinary/common share.

The KSEI registered-securities "Shares" directory is a second official reference for securities registered as shares. A match there is useful corroboration that a code is registered in the shares category, but the page does not establish whether the share class is ordinary/common or preferred. It must not be treated as proof of ordinary-share status.

## Evidence levels

| Evidence | What it can establish | What it cannot establish |
| --- | --- | --- |
| IDX Daftar Saham row | Code, issuer name, listing date, share-count field, listing board as shown by IDX | Ordinary/common vs preferred share class |
| KSEI Registered Securities - Shares match | Code appears in KSEI's registered-shares directory | Ordinary/common vs preferred share class; current trading eligibility |
| IDX issuer profile / official security-type field, when captured and schema-verified | The exact security category represented by that field | Ordinary/common status unless the field's documented semantics distinguish share class |
| Issuer prospectus, listing circular, or official corporate disclosure identifying the listed class | Ordinary/common or preferred status for that specific listed security, if explicit | Current listing/trading status unless the disclosure is current |
| Current IDX listing/suspension/delisting notice | Status for the notice's effective date and scope | Instrument class unless explicitly stated |

## Classification outcomes

- `ORDINARY_SHARE_VERIFIED`: explicit authoritative evidence identifies the listed class as ordinary/common shares. Record source URL, document title, retrieval date, effective date (if stated), and a concise evidence excerpt or page reference.
- `PREFERRED_SHARE_VERIFIED`: explicit authoritative evidence identifies the listed class as preferred shares. Exclude from the ordinary-share screening universe unless product scope is deliberately expanded.
- `NON_SHARE_VERIFIED`: authoritative evidence identifies a non-share instrument. Exclude from the ordinary-share screening universe.
- `SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN`: official evidence confirms a share security, but does not distinguish ordinary/common from preferred. Keep for manual review; do not admit as ordinary shares.
- `REVIEW_REQUIRED`: evidence is missing, ambiguous, stale, or contradictory.

## Listing status is a separate decision

Instrument type and listing status must not be collapsed into one field. Use separate outcomes for active/listed, suspended, delisted, and unknown/review-required states. A company appearing in a directory snapshot is evidence of inclusion in that snapshot only; it is not a substitute for checking current suspension or delisting notices.

## Fail-closed implementation rules

1. Never infer ordinary-share status from the IDX workbook's `Saham` count, issuer name, ticker pattern, board, or the `Tbk` suffix.
2. Never treat KSEI "Shares" membership alone as proof of ordinary shares.
3. Do not coerce unverified string/number flags into booleans.
4. Keep all records in `REVIEW_REQUIRED` until evidence supports a more specific outcome.
5. Store provenance per decision: source URL, source publisher, document/page title, retrieval timestamp, effective date, evidence field/page, and decision reviewer.
6. Conflicting or stale evidence returns the record to `REVIEW_REQUIRED`; do not silently choose one source.
7. Do not import or activate candidates in Neon STAGING until a reviewed, reproducible allowlist exists.
8. This policy is metadata-only. It authorizes no ETL run, database write, production access, or merge to `main`.

## Official reference sources

- IDX listed-company directory: https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham
- IDX company profiles: https://www.idx.id/id/perusahaan-tercatat/profil-perusahaan-tercatat/
- KSEI registered securities - Shares: https://web.ksei.co.id/services/registered-securities/shares?setLocale=en-US

## Current project decision

The 944-row workbook dated 2026-12-13 remains a candidate directory inventory, not a verified ordinary-share allowlist. Current Neon STAGING reconciliation remains unchanged: 45 of 944 source codes exist in `public.stocks`; 899 are absent; all 45 existing rows have a missing board value. No database changes are made by this policy.
