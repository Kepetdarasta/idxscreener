# Preview Database Read-Only Verification

Status: pending operator verification. This document does not change Vercel settings or database privileges.

## Current application behavior

- `web/lib/db.ts` constructs the Neon client from `DATABASE_URL`.
- The source comment requests a read-only `dashboard_ro` role, but the application does not inspect the connected role or enforce read-only permissions.
- The CI build supplies a dummy local `DATABASE_URL`; this does not validate the Vercel Preview connection.
- The latest known Vercel Preview deployment is Ready, but deployment readiness alone does not prove database role permissions.

## Required Vercel Preview configuration review

In the Vercel project settings, inspect Environment Variables without copying or sharing secret values:

1. Confirm `DATABASE_URL` is enabled for **Preview** only for this deployment.
2. Confirm its Neon host/project is the STAGING project, not Production.
3. Confirm the connection user is the dedicated read-only dashboard role (expected role name: `dashboard_ro`).
4. Do not change Production variables or reveal connection strings in screenshots or chat.

The Preview URL currently associated with PR #3 is:
`https://idxscreener-git-feature-hybrid-preview-foundation-kepet.vercel.app`

## Read-only SQL verification

Run the following SELECT statements in the Neon SQL Editor for the STAGING project. Do not run any DDL, DML, migration, or ETL command.

```sql
SELECT
  current_database() AS database_name,
  current_user AS connected_role,
  current_setting('transaction_read_only') AS transaction_read_only;

SELECT
  rolname,
  rolsuper,
  rolcreatedb,
  rolcreaterole,
  rolreplication
FROM pg_roles
WHERE rolname = current_user;

SELECT
  has_table_privilege(current_user, 'public.stocks', 'SELECT') AS can_select_stocks,
  has_table_privilege(current_user, 'public.stocks', 'INSERT') AS can_insert_stocks,
  has_table_privilege(current_user, 'public.stocks', 'UPDATE') AS can_update_stocks,
  has_table_privilege(current_user, 'public.stocks', 'DELETE') AS can_delete_stocks,
  has_table_privilege(current_user, 'public.daily_ohlcv', 'SELECT') AS can_select_daily_ohlcv,
  has_table_privilege(current_user, 'public.daily_ohlcv', 'INSERT') AS can_insert_daily_ohlcv,
  has_table_privilege(current_user, 'public.daily_ohlcv', 'UPDATE') AS can_update_daily_ohlcv,
  has_table_privilege(current_user, 'public.daily_ohlcv', 'DELETE') AS can_delete_daily_ohlcv;
```

## Acceptance criteria

- Database is the intended STAGING database (currently expected name: `neondb`).
- Connected role is the dedicated read-only dashboard role.
- `rolsuper`, `rolcreatedb`, `rolcreaterole`, and `rolreplication` are all false.
- SELECT privileges needed by dashboard queries are true.
- INSERT, UPDATE, and DELETE privileges on dashboard source tables are false.
- `transaction_read_only` is `on` when the session is explicitly placed in read-only mode. A normal SQL Editor session may report `off`; this setting alone is not proof of role permissions.

If any write privilege is true, stop and do not use that connection for Preview until the Neon role grants are reviewed. Never paste a connection string or password into chat.

## Scope and safety

This is a verification checklist only. No credentials are read, changed, or committed. No database connection, ETL, migration, or database write is performed by this document. PR #3 remains Draft and unmerged.


## Result of operator verification — 2026-12-17

The operator returned the following results for the STAGING SQL Editor session:

- Database: `neondb`
- Connected role: `neondb_owner`
- `transaction_read_only`: `on` in the earlier session check
- `rolsuper`: false
- `rolcreatedb`: true
- `rolcreaterole`: true
- `rolreplication`: true
- `SELECT`, `INSERT`, `UPDATE`, and `DELETE` privileges: true on both `public.stocks` and `public.daily_ohlcv`

Conclusion: this connection is not an appropriately restricted dashboard identity. The transaction-level read-only setting does not remove the role's write privileges or elevated role attributes. Do not configure this owner connection as the Preview dashboard credential.

## Dashboard read dependency inventory

The current Next.js Preview code reads these database objects:

- `public.stocks`
- `public.daily_ohlcv`
- `public.market_index`
- `public.v_screening_latest`
- `public.phase_history`
- `public.screening_results`
- `public.swing_trades`

A dedicated dashboard role should receive only the SELECT access required for these objects. Do not grant it membership in `neondb_owner`, and do not grant broad write privileges. Before granting access, inspect existing direct and PUBLIC grants so inherited PUBLIC permissions do not accidentally expose writes. Review view ownership/security behavior before granting access to `v_screening_latest`.

## Safe remediation sequence (not executed)

1. In the Neon STAGING project, create a separate login role for the dashboard (for example, `dashboard_ro`) with a newly generated password. Do not store the password in Git or chat.
2. Ensure the new role has no membership in `neondb_owner` or any writer/owner role.
3. Grant SELECT only on the seven dashboard-read objects listed above, after reviewing view behavior and any required dependencies.
4. Verify the new role attributes are all false: `rolsuper`, `rolcreatedb`, `rolcreaterole`, and `rolreplication`.
5. Verify SELECT is true and INSERT/UPDATE/DELETE are false on the dashboard source tables. Also inspect PUBLIC grants and inherited memberships.
6. Configure the new connection string only for Vercel Preview's `DATABASE_URL`, after confirming the Neon host is the STAGING project. Do not change Production environment variables.
7. Redeploy Preview and verify dashboard pages load using the dedicated role.

No role, grant, credential, Vercel variable, or database object has been created or changed as part of this audit. These are proposed manual remediation steps only. PR #3 remains Draft and unmerged.
