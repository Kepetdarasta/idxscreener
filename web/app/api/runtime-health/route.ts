import { NextResponse } from "next/server";
import { sql } from "@/lib/db";

export const dynamic = "force-dynamic";

type RuntimeCheckRow = {
  database_name: string;
  role_name: string;
  can_connect: boolean;
  can_use_public: boolean;
  can_select_all: boolean;
  can_write_any: boolean;
};

export async function GET() {
  const environment = process.env.VERCEL_ENV ?? "unknown";
  const expectedRole =
    environment === "production"
      ? "dashboard_ro"
      : environment === "preview"
        ? "hybrid_preview_ro"
        : null;

  if (!expectedRole) {
    return NextResponse.json(
      { ok: false, environment, reason: "Unsupported deployment environment." },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  try {
    const result = (await sql`
      SELECT
        current_database() AS database_name,
        current_user AS role_name,
        has_database_privilege(current_user, current_database(), 'CONNECT') AS can_connect,
        has_schema_privilege(current_user, 'public', 'USAGE') AS can_use_public,
        (
          SELECT bool_and(has_table_privilege(current_user, 'public.' || object_name, 'SELECT'))
          FROM (VALUES
            ('stocks'),
            ('daily_ohlcv'),
            ('market_index'),
            ('phase_history'),
            ('screening_results'),
            ('swing_trades'),
            ('v_screening_latest')
          ) AS required(object_name)
        ) AS can_select_all,
        (
          SELECT bool_or(
            has_table_privilege(current_user, 'public.' || object_name, 'INSERT')
            OR has_table_privilege(current_user, 'public.' || object_name, 'UPDATE')
            OR has_table_privilege(current_user, 'public.' || object_name, 'DELETE')
          )
          FROM (VALUES
            ('stocks'),
            ('daily_ohlcv'),
            ('market_index'),
            ('phase_history'),
            ('screening_results'),
            ('swing_trades'),
            ('v_screening_latest')
          ) AS required(object_name)
        ) AS can_write_any
    `) as unknown as RuntimeCheckRow[];

    const row = result[0];
    const checks = {
      database: row?.database_name === "neondb",
      role: row?.role_name === expectedRole,
      connect: row?.can_connect === true,
      schema: row?.can_use_public === true,
      select: row?.can_select_all === true,
      writesBlocked: row?.can_write_any === false,
    };
    const ok = Object.values(checks).every(Boolean);

    return NextResponse.json(
      { ok, environment, checks },
      {
        status: ok ? 200 : 503,
        headers: { "Cache-Control": "no-store" },
      },
    );
  } catch {
    return NextResponse.json(
      {
        ok: false,
        environment,
        checks: {
          database: false,
          role: false,
          connect: false,
          schema: false,
          select: false,
          writesBlocked: false,
        },
      },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
