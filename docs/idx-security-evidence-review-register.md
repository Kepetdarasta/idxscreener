# Per-Security Universe Evidence Review Register

Generated from `data/universe/idx_universe_codes_20261213.csv` (944 unique IDX candidate codes). This is a blank evidence-review register; it does not classify any issuer or authorize database import.

## Rules

- Review class, listing status, and trading status as separate dimensions.
- Do not infer ordinary-share status from an IDX listing row, a KSEI Shares-directory match, issuer name, or the `Saham` shares-outstanding column.
- KSEI membership confirms a share-security directory match only; it does not establish ordinary vs preferred class.
- Only set `ordinary_share_verified=true` when class is explicitly verified with security-specific evidence and listing status is separately verified as active-listed.
- Suspended but still active-listed ordinary shares remain in the master universe. Record `trading_status=SUSPENDED`; suspension is not delisting.
- Use HTTPS source URLs and complete provenance: publisher, document title, retrieval date, effective date, exact reference, and reviewer.
- Leave unknown values pending/blank. Do not guess. The validator in `src/universe/evidence.py` defines accepted evidence fields and statuses.

## Workflow

1. Gather official, security-specific evidence for each code.
2. Fill class and listing evidence independently.
3. Record trading status separately where an authoritative source is available.
4. Validate completed records with the evidence validator and admission gate.
5. Only after review and explicit approval, prepare a separate staging-only master-universe import. This register itself is not an import file.

## Source snapshot

- Candidate source: IDX workbook dated 2026-12-13, represented by the code-only CSV above.
- Candidate codes: 944.
- Initial values: class pending, listing pending, trading status unknown.
