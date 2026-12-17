# IDX Stock-Type Aggregate Cross-Check — 2026-12-15

## Purpose

Record a newly identified official IDX aggregate classification that is relevant
to the 944-code candidate snapshot. This is a cross-check, not a per-security
classification and not an import authorization.

## Official sources inspected

1. IDX Daily Statistics PDF, file `ds_261120.pdf`, page 4:
   https://www.idx.co.id/Media/qedkgyt4/ds_261120.pdf
   The page reports Stocks — By Stock Types: Common 944, Other 1, All 945.
2. IDX Daftar Saham page:
   https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham
   The page currently displays 944 rows in the search result.
3. Project source workbook `Daftar Saham - 20261213.xlsx`, audited in
   `docs/idx-official-workbook-audit-20261213.md`, contains 944 unique codes.

## What this establishes

- IDX's daily statistical report reports 944 Common stock-type listings and
  one Other stock-type listing in its published snapshot.
- The project's 2026-12-13 Daftar Saham workbook contains 944 unique codes.
- The counts are numerically consistent (944 versus 944), and this is useful
  aggregate corroboration for the candidate universe.

## What this does NOT establish

- The PDF does not provide the code of the one security classified as Other.
- Equal aggregate counts do not prove that the 944 codes in the workbook are
  exactly the 944 Common securities in the PDF. The snapshots may have
  different effective times and membership changes.
- It does not establish active listing status for each code on the review date.
- It does not resolve the three missing board values in the workbook.
- It does not prove that every code in the project candidate file is ordinary
  share class.

Therefore, do not populate `ordinary_share_verified=true`, do not set
`instrument_type=ORDINARY_SHARE` for all candidates, and do not expand the
master allowlist from this aggregate count alone.

## Next evidence action

Seek an official code-level source or official downloadable list that maps each
security code to stock type (Common/Other), preferably from IDX. If IDX only
publishes aggregate stock-type counts, record this as aggregate corroboration
and retain the issuer/security-level fail-closed review process. Independently
verify active listing status and trading/suspension status.

## Project safety

No database access or writes were performed for this research. No ETL was run.
No production resource was accessed. No branch merge or deployment occurred.
