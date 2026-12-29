import { neon } from "@neondatabase/serverless";
import { NextResponse } from "next/server";
import {
  fetchYahooDaily,
  mapWithConcurrency,
  type YahooBar,
} from "@/lib/yahoo-eod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 300;

const PROCESS_NAME = "yahoo_eod";
const DAILY_BATCH_SIZE = 1000;
const BOOTSTRAP_BATCH_SIZE = 50;
const FETCH_CONCURRENCY = 10;
const STAGING_ALLOWED_HOST = "ep-little-dawn-ao4gpkez-pooler.c-2.ap-southeast-1.aws.neon.tech";
const VOLUME_EVIDENCE =
  "IDX public Stock Summary vs Yahoo Finance .JK exact volume matches for AADI, AALI and ACES on 2026-11-20; volume stored in shares, not lots.";

type TargetConfig = {
  target: "STAGING" | "PRODUCTION";
  connectionString: string;
  expectedRole: string;
  allowedHost: string;
};

type JobState = {
  cursor_position: number;
  total_stocks: number;
  status: string;
};

type FetchResult = {
  stockCode: string;
  bars: YahooBar[];
  invalidRows: number;
  error?: string;
};

function jakartaDate(value: Date): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Jakarta",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(value);
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}`;
}

function getTargetConfig(): TargetConfig {
  const environment = process.env.VERCEL_ENV;
  const target = process.env.IDX_ETL_TARGET;
  let connectionString: string | undefined;
  let expectedRole = "";
  let allowedHost = "";

  if (environment === "preview" && target === "STAGING") {
    connectionString = process.env.STAGING_ETL_DATABASE_URL;
    expectedRole = "idxscreener_staging_writer";
    allowedHost = STAGING_ALLOWED_HOST;
  } else if (environment === "production" && target === "PRODUCTION") {
    connectionString = process.env.PRODUCTION_ETL_DATABASE_URL;
    expectedRole = "idxscreener_production_writer";
    allowedHost = process.env.PRODUCTION_ETL_ALLOWED_HOST ?? "";
  } else {
    throw new Error("ETL target blocked: Vercel environment and IDX_ETL_TARGET do not match.");
  }

  if (!connectionString) throw new Error("The dedicated ETL database URL is missing.");
  if (!allowedHost) throw new Error("The approved Neon ETL host is not configured.");

  const parsed = new URL(connectionString);
  if (parsed.protocol !== "postgres:" && parsed.protocol !== "postgresql:") {
    throw new Error("ETL database URL must use PostgreSQL.");
  }
  if (parsed.hostname.toLowerCase() !== allowedHost.toLowerCase()) {
    throw new Error("ETL database host does not match the approved target.");
  }
  if (decodeURIComponent(parsed.pathname.slice(1)) !== "neondb") {
    throw new Error("ETL database must be neondb.");
  }
  if (decodeURIComponent(parsed.username) !== expectedRole || !parsed.password) {
    throw new Error("ETL database role does not match the approved least-privilege writer.");
  }

  return {
    target: target as "STAGING" | "PRODUCTION",
    connectionString,
    expectedRole,
    allowedHost,
  };
}

export async function GET(request: Request) {
  const requestUrl = new URL(request.url);
  const mode = requestUrl.searchParams.get("mode") ?? "daily";
  const cronSecret = process.env.CRON_SECRET;
  const cronAuthorized = Boolean(
    cronSecret && request.headers.get("authorization") === `Bearer ${cronSecret}`,
  );
  const previewManualToken = process.env.STAGING_ETL_MANUAL_TOKEN;
  const previewManualAuthorized = Boolean(
    process.env.VERCEL_ENV === "preview"
    && process.env.IDX_ETL_TARGET === "STAGING"
    && mode === "bootstrap"
    && previewManualToken
    && requestUrl.searchParams.get("manual_token") === previewManualToken,
  );
  const productionManualToken = process.env.PRODUCTION_ETL_MANUAL_TOKEN;
  const productionManualAuthorized = Boolean(
    process.env.VERCEL_ENV === "production"
    && process.env.IDX_ETL_TARGET === "PRODUCTION"
    && process.env.IDX_ETL_ALLOW_BOOTSTRAP === "true"
    && (mode === "bootstrap" || mode === "daily")
    && productionManualToken
    && requestUrl.searchParams.get("manual_token") === productionManualToken,
  );
  if (!cronAuthorized && !previewManualAuthorized && !productionManualAuthorized) {
    return NextResponse.json(
      { ok: false, error: "Unauthorized." },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  if (mode !== "daily" && mode !== "bootstrap") {
    return NextResponse.json(
      { ok: false, error: "Mode must be daily or bootstrap." },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  let target: TargetConfig;
  try {
    target = getTargetConfig();
  } catch (error) {
    return NextResponse.json(
      { ok: false, error: error instanceof Error ? error.message : "Target validation failed." },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (
    mode === "bootstrap"
    && target.target === "PRODUCTION"
    && process.env.IDX_ETL_ALLOW_BOOTSTRAP !== "true"
  ) {
    return NextResponse.json(
      { ok: false, error: "Production bootstrap is not enabled." },
      { status: 403, headers: { "Cache-Control": "no-store" } },
    );
  }

  const processName = mode === "bootstrap" ? "yahoo_eod_bootstrap" : PROCESS_NAME;
  const batchLogName = `${processName}_batch`;
  const batchSize = mode === "bootstrap" ? BOOTSTRAP_BATCH_SIZE : DAILY_BATCH_SIZE;
  const yahooRange = mode === "bootstrap" ? "2y" : "10d";
  const startedAt = new Date();
  const runDate = jakartaDate(startedAt);
  const sql = neon(target.connectionString);

  const upsertBars = async (bars: YahooBar[]): Promise<void> => {
    const chunkSize = 1000;
    const columnsPerRow = 17;
    for (let offset = 0; offset < bars.length; offset += chunkSize) {
      const chunk = bars.slice(offset, offset + chunkSize);
      const params: unknown[] = [];
      const values = chunk.map((bar, index) => {
        const base = index * columnsPerRow;
        params.push(
          bar.stockCode, bar.tradeDate, bar.open, bar.high, bar.low, bar.close,
          bar.volume, 0, 0, "yahoo_finance", "yahoo_chart_api_v8_auto_adjust_false",
          "unknown", "shares", VOLUME_EVIDENCE, "not_available_from_yahoo",
          "not_available_from_yahoo", new Date().toISOString(),
        );
        return `(${Array.from({ length: columnsPerRow }, (_, i) => "$" + (base + i + 1)).join(",")})`;
      });
      const query = `
        INSERT INTO public.daily_ohlcv (
          stock_code, trade_date, open_price, high_price, low_price, close_price,
          volume, value, frequency, source, source_version, price_adjustment,
          volume_unit, volume_unit_evidence, value_source, frequency_source, ingested_at
        )
        VALUES ${values.join(",")}
        ON CONFLICT (stock_code, trade_date) DO UPDATE SET
          open_price = EXCLUDED.open_price,
          high_price = EXCLUDED.high_price,
          low_price = EXCLUDED.low_price,
          close_price = EXCLUDED.close_price,
          volume = EXCLUDED.volume,
          source = EXCLUDED.source,
          source_version = EXCLUDED.source_version,
          price_adjustment = EXCLUDED.price_adjustment,
          volume_unit = EXCLUDED.volume_unit,
          volume_unit_evidence = EXCLUDED.volume_unit_evidence,
          value_source = COALESCE(daily_ohlcv.value_source, 'legacy_unverified'),
          frequency_source = COALESCE(daily_ohlcv.frequency_source, 'legacy_unverified'),
          ingested_at = EXCLUDED.ingested_at
      `;
      await sql.query(query, params);
    }
  };

  const writeBatchLog = async (values: {
    runDate: string;
    processName: string;
    status: string;
    stocksTotal: number;
    stocksSuccess: number;
    stocksFailed: number;
    errorMessage: string | null;
    startedAt: string;
    finishedAt: string;
  }): Promise<void> => {
    await sql`
      INSERT INTO public.etl_log (
        run_date, process_name, status, stocks_total, stocks_success,
        stocks_failed, error_message, started_at, finished_at
      )
      VALUES (
        ${values.runDate}, ${values.processName}, ${values.status},
        ${values.stocksTotal}, ${values.stocksSuccess}, ${values.stocksFailed},
        ${values.errorMessage}, ${values.startedAt}, ${values.finishedAt}
      )
    `;
  };

  try {
    const stockRows = (await sql`
      SELECT stock_code
      FROM public.stocks
      WHERE is_active = TRUE
        AND instrument_type = 'ORDINARY_SHARE'
        AND instrument_type_verified = TRUE
        AND listing_status = 'ACTIVE_LISTED'
      ORDER BY stock_code
    `) as Array<{ stock_code: string }>;

    const codes = stockRows.map((row) => String(row.stock_code).trim().toUpperCase());
    if (codes.length === 0) {
      return NextResponse.json(
        { ok: false, target: target.target, error: "No verified ordinary shares in master." },
        { status: 409, headers: { "Cache-Control": "no-store" } },
      );
    }

    await sql`
      INSERT INTO public.etl_job_state (
        process_name, run_date, cursor_position, total_stocks, status
      )
      VALUES (${processName}, ${runDate}, 0, ${codes.length}, 'running')
      ON CONFLICT (process_name, run_date) DO NOTHING
    `;

    const leaseRows = (await sql`
      UPDATE public.etl_job_state
      SET lease_until = now() + interval '310 seconds',
          total_stocks = ${codes.length},
          updated_at = now()
      WHERE process_name = ${processName}
        AND run_date = ${runDate}
        AND status = 'running'
        AND (lease_until IS NULL OR lease_until < now())
      RETURNING cursor_position, total_stocks, status
    `) as JobState[];

    if (leaseRows.length === 0) {
      const [state] = (await sql`
        SELECT cursor_position, total_stocks, status
        FROM public.etl_job_state
        WHERE process_name = ${processName} AND run_date = ${runDate}
      `) as JobState[];
      return NextResponse.json(
        {
          ok: true,
          target: target.target,
          mode,
          status: state?.status ?? "busy",
          cursor: state?.cursor_position ?? 0,
          total: state?.total_stocks ?? codes.length,
          message: "Batch already leased or today's run is complete.",
        },
        { headers: { "Cache-Control": "no-store" } },
      );
    }

    const cursor = Number(leaseRows[0].cursor_position);
    const batch = codes.slice(cursor, cursor + batchSize);
    if (batch.length === 0) {
      await sql`
        UPDATE public.etl_job_state
        SET status = 'completed', lease_until = NULL,
            completed_at = now(), updated_at = now()
        WHERE process_name = ${processName} AND run_date = ${runDate}
      `;
      return NextResponse.json(
        { ok: true, target: target.target, mode, status: "completed", cursor, total: codes.length },
        { headers: { "Cache-Control": "no-store" } },
      );
    }

    const results = await mapWithConcurrency(batch, FETCH_CONCURRENCY, async (stockCode): Promise<FetchResult> => {
      try {
        const normalized = await fetchYahooDaily(stockCode, { asOfDate: runDate, range: yahooRange });
        return {
          stockCode,
          bars: normalized.bars,
          invalidRows: normalized.invalidRows,
        };
      } catch (error) {
        return {
          stockCode,
          bars: [],
          invalidRows: 0,
          error: error instanceof Error ? error.message : String(error),
        };
      }
    });

    const failed = results.filter((result) => result.error);
    const successful = results.filter((result) => !result.error);
    const noDataTickers = successful.filter((result) => result.bars.length === 0).length;
    const bars = successful.flatMap((result) => result.bars);
    const invalidRows = results.reduce((sum, result) => sum + result.invalidRows, 0);
    const failureLimit = Math.max(5, Math.ceil(batch.length * 0.1));
    const finishedAt = new Date();
    const warnings = [
      failed.length ? failed.slice(0, 12).map((result) => result.error).join(" | ") : null,
      invalidRows ? `${invalidRows} invalid Yahoo candle rows were skipped.` : null,
      noDataTickers ? `${noDataTickers} tickers returned no Yahoo candles in the requested range; master rows were retained.` : null,
    ].filter(Boolean);
    const errorMessage = warnings.length ? warnings.join(" | ") : null;

    if (failed.length > failureLimit) {
      await writeBatchLog({
        runDate,
        processName: batchLogName,
        status: "FAILED",
        stocksTotal: batch.length,
        stocksSuccess: successful.length,
        stocksFailed: failed.length,
        errorMessage,
        startedAt: startedAt.toISOString(),
        finishedAt: finishedAt.toISOString(),
       });
      await sql`
        UPDATE public.etl_job_state
        SET lease_until = NULL, last_error = ${errorMessage}, updated_at = now()
        WHERE process_name = ${processName} AND run_date = ${runDate}
      `;
      return NextResponse.json(
        {
          ok: false,
          target: target.target,
          mode,
          status: "retry_required",
          cursor,
          total: codes.length,
          batch_size: batch.length,
          failed_tickers: failed.length,
          failure_limit: failureLimit,
        },
        { status: 503, headers: { "Cache-Control": "no-store" } },
      );
    }

    await upsertBars(bars);

    const nextCursor = cursor + batch.length;
    const completed = nextCursor >= codes.length;
    const batchStatus = failed.length || invalidRows ? "PARTIAL" : "SUCCESS";
    await writeBatchLog({
      runDate,
      processName: batchLogName,
      status: batchStatus,
      stocksTotal: batch.length,
      stocksSuccess: successful.length,
      stocksFailed: failed.length,
      errorMessage,
      startedAt: startedAt.toISOString(),
      finishedAt: finishedAt.toISOString(),
     });

    await sql`
      UPDATE public.etl_job_state
      SET cursor_position = ${nextCursor},
          status = ${completed ? "completed" : "running"},
          lease_until = NULL,
          last_error = ${errorMessage},
          updated_at = now(),
          completed_at = CASE WHEN ${completed} THEN now() ELSE NULL END
      WHERE process_name = ${processName} AND run_date = ${runDate}
    `;

    let aggregate = null;
    if (completed) {
      const [summary] = (await sql`
        SELECT
          COALESCE(SUM(stocks_total), 0)::int AS stocks_total,
          COALESCE(SUM(stocks_success), 0)::int AS stocks_success,
          COALESCE(SUM(stocks_failed), 0)::int AS stocks_failed,
          COUNT(*) FILTER (WHERE status <> 'SUCCESS')::int AS partial_batches
        FROM public.etl_log
        WHERE run_date = ${runDate} AND process_name = ${batchLogName}
      `) as Array<{
        stocks_total: number;
        stocks_success: number;
        stocks_failed: number;
        partial_batches: number;
      }>;
      aggregate = summary;
      await sql`
        INSERT INTO public.etl_log (
          run_date, process_name, status, stocks_total, stocks_success,
          stocks_failed, error_message, started_at, finished_at
        )
        VALUES (
          ${runDate}, ${processName},
          ${Number(summary.stocks_failed) > 0 || Number(summary.partial_batches) > 0 ? "PARTIAL" : "SUCCESS"},
          ${summary.stocks_total}, ${summary.stocks_success}, ${summary.stocks_failed},
          ${Number(summary.stocks_failed) > 0 ? "One or more Yahoo ticker requests failed; see the matching batch log entries." : null},
          ${startedAt.toISOString()}, ${finishedAt.toISOString()}
        )
      `;
    }

    const latestTradeDate = bars.reduce<string | null>(
      (latest, bar) => (latest === null || bar.tradeDate > latest ? bar.tradeDate : latest),
      null,
    );

    return NextResponse.json(
      {
        ok: true,
        target: target.target,
        mode,
        status: completed ? "completed" : batchStatus.toLowerCase(),
        run_date: runDate,
        cursor_start: cursor,
        cursor_end: nextCursor,
        total_stocks: codes.length,
        batch_stocks: batch.length,
        successful_requests: successful.length,
        failed_requests: failed.length,
        no_data_tickers: noDataTickers,
        invalid_rows_skipped: invalidRows,
        ohlcv_rows_upserted: bars.length,
        latest_trade_date: latestTradeDate,
        aggregate,
      },
      { headers: { "Cache-Control": "no-store" } },
    );
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    try {
      await sql`
        UPDATE public.etl_job_state
        SET lease_until = NULL, last_error = ${message.slice(0, 4000)}, updated_at = now()
        WHERE process_name = ${processName} AND run_date = ${runDate}
      `;
    } catch {
      // Keep the original ETL error; a failed DB connection may also block lease cleanup.
    }
    return NextResponse.json(
      { ok: false, target: target.target, mode, run_date: runDate, error: message.slice(0, 500) },
      { status: 500, headers: { "Cache-Control": "no-store" } },
    );
  }
}
