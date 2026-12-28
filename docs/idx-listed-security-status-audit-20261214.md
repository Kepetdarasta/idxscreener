# IDX Listed-Security Status and Preferred-Share Exception Audit — 2026-12-14

## Purpose

Record authoritative IDX evidence relevant to distinguishing the exchange's listed-share directory from the ordinary/common-share universe. This is a metadata and evidence audit only; it does not authorize a database import.

## Source findings

### IDX listed-company profile directory

The IDX listed-company profile page currently presents 944 entries under the category "Saham" and exposes stock code, company name, and listing date. This supports that the workbook's 944-row inventory is an IDX listed-share directory snapshot. It does not, by itself, prove that every code represents ordinary/common shares.

Source: https://idx.co.id/id/perusahaan-tercatat/profil-perusahaan-tercatat/

### IDX special-monitoring page: explicit preferred-share exception

The IDX page "Efek Pada Papan Pemantauan Khusus" explicitly states that an additional preferred share is listed on the Watchlist Board and receives special notation "X": PT Centex Tbk (Preferred Stock — CNTB).

Source: https://www.idx.co.id/id/perusahaan-tercatat/daftar-efek-pemantauan-khusus

The 944-code candidate CSV and KSEI reconciliation artifact were checked: CNTB is not present in the 944 candidate codes. Therefore this known preferred-share exception is not part of the 944-code workbook candidate set. This is a specific verified exception, not proof that no other preferred classes exist.

### OJK definition

OJK's 2023 Capital Market Pocket Book distinguishes ordinary shares from preferred shares. This confirms that the two classes are materially different instrument classes and should not be conflated in the screener's ordinary-share universe.

Source: https://www.ojk.go.id/id/berita-dan-kegiatan/info-terkini/Documents/Pages/Buku-Saku-Pasar-Modal/BUKU%20SAKU%20PSR%20MODAL%20OJK%202023.pdf

## Candidate-set impact

- IDX directory inventory: 944 codes.
- KSEI Registered Securities — Shares match: 942.
- Not found in KSEI snapshot: AMAN, PRIM.
- Known IDX-published preferred-share exception: CNTB.
- CNTB in 944 candidate inventory: no.
- Ordinary/common shares conclusively verified by KSEI membership alone: 0.

## Decision

Do not promote all 942 KSEI matches to `ORDINARY_SHARE_VERIFIED`. KSEI Shares membership confirms a registered-share-directory match only. The 942 records remain `SHARE_SECURITY_CONFIRMED_CLASS_UNKNOWN`; AMAN and PRIM remain `REVIEW_REQUIRED`.

The specific CNTB preferred-share exception is recorded separately. It is not used to infer the class of any other ticker.

## Next verification gates

1. Obtain security-class evidence per listed security from the issuer's prospectus, listing circular, articles/capital-structure disclosures, or an authoritative IDX/OJK disclosure.
2. Track share classes separately from issuer identity; one issuer may have more than one class or series.
3. Capture current listing/suspension/delisting status separately from instrument class.
4. Build a reviewed allowlist only after per-security evidence and review provenance are attached.
5. Only then prepare a read-only dry-run reconciliation against Neon STAGING; do not write or activate candidates before approval.

## Safety

No Neon database connection, database write, ETL execution, production access, or merge to `main` occurred for this audit.
