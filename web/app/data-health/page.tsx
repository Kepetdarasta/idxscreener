import { sql } from "@/lib/db";
import {
  assessFreshnessRows,
  getLatestCompletedIdxTradingDate,
  getJakartaDate,
  type FreshnessStatus,
} from "@/lib/idx-freshness";

export const dynamic = "force-dynamic";

type DatabaseFreshnessRow = {
  code: string;
  name: string;
  latestDate: string | null;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
};

type EtlRunRow = {
  runDate: string;
  processName: string;
  status: string;
  stocksTotal: number;
  stocksSuccess: number;
  stocksFailed: number;
  errorMessage: string | null;
  startedAtWib: string;
  finishedAtWib: string | null;
  durationSec: number | null;
};

type EtlJobStateRow = {
  runDate: string;
  processName: string;
  status: string;
  cursorPosition: number;
  totalStocks: number;
  lastError: string | null;
  updatedAtWib: string;
  completedAtWib: string | null;
};

type EtlWarningRow = {
  runDate: string;
  processName: string;
  status: string;
  stocksTotal: number;
  stocksSuccess: number;
  stocksFailed: number;
  errorMessage: string | null;
};

const STATUS_LABELS: Record<FreshnessStatus, string> = {
  FRESH: "Segar",
  ZERO_VOLUME: "Volume nol",
  MISSING_EXPECTED_DATE: "Tidak ada candle tanggal target",
  NO_HISTORY: "Belum ada histori",
  INVALID_BAR: "Candle tidak valid",
  CURRENT_SESSION_UNCONFIRMED: "Sesi hari ini belum final",
  FUTURE_DATA: "Tanggal data di masa depan",
};

const STATUS_ORDER: FreshnessStatus[] = [
  "FRESH",
  "ZERO_VOLUME",
  "MISSING_EXPECTED_DATE",
  "NO_HISTORY",
  "INVALID_BAR",
  "CURRENT_SESSION_UNCONFIRMED",
  "FUTURE_DATA",
];

function formatNumber(value: number | null): string {
  return value === null ? "–" : new Intl.NumberFormat("id-ID").format(value);
}

export default async function DataHealth() {
  const now = new Date();
  const todayDate = getJakartaDate(now);
  const calendar = getLatestCompletedIdxTradingDate(now);
  const [etlRuns, jobStates, batchWarnings] = await Promise.all([
    sql`
      SELECT
        to_char(run_date, 'YYYY-MM-DD') AS "runDate",
        process_name AS "processName",
        status,
        stocks_total::int AS "stocksTotal",
        stocks_success::int AS "stocksSuccess",
        stocks_failed::int AS "stocksFailed",
        error_message AS "errorMessage",
        to_char(started_at + interval '7 hours', 'YYYY-MM-DD HH24:MI:SS') AS "startedAtWib",
        CASE WHEN finished_at IS NULL THEN NULL
          ELSE to_char(finished_at + interval '7 hours', 'YYYY-MM-DD HH24:MI:SS') END AS "finishedAtWib",
        duration_sec::int AS "durationSec"
      FROM etl_log
      WHERE process_name IN ('yahoo_eod', 'yahoo_eod_bootstrap')
      ORDER BY started_at DESC
      LIMIT 10
    ` as unknown as EtlRunRow[],
    sql`
      SELECT
        to_char(run_date, 'YYYY-MM-DD') AS "runDate",
        process_name AS "processName",
        status,
        cursor_position::int AS "cursorPosition",
        total_stocks::int AS "totalStocks",
        last_error AS "lastError",
        to_char(updated_at AT TIME ZONE 'Asia/Jakarta', 'YYYY-MM-DD HH24:MI:SS') AS "updatedAtWib",
        CASE WHEN completed_at IS NULL THEN NULL
          ELSE to_char(completed_at AT TIME ZONE 'Asia/Jakarta', 'YYYY-MM-DD HH24:MI:SS') END AS "completedAtWib"
      FROM etl_job_state
      ORDER BY run_date DESC, process_name
      LIMIT 10
    ` as unknown as EtlJobStateRow[],
    sql`
      SELECT
        to_char(run_date, 'YYYY-MM-DD') AS "runDate",
        process_name AS "processName",
        status,
        stocks_total::int AS "stocksTotal",
        stocks_success::int AS "stocksSuccess",
        stocks_failed::int AS "stocksFailed",
        error_message AS "errorMessage"
      FROM etl_log
      WHERE process_name IN ('yahoo_eod_batch', 'yahoo_eod_bootstrap_batch')
        AND (status <> 'SUCCESS' OR error_message IS NOT NULL)
      ORDER BY started_at DESC
      LIMIT 8
    ` as unknown as EtlWarningRow[],
  ]);
  const rows = calendar.expectedDate
    ? await sql`
        SELECT
          s.stock_code AS code,
          s.stock_name AS name,
          to_char(last_bar.trade_date, 'YYYY-MM-DD') AS "latestDate",
          last_bar.open_price::float AS open,
          last_bar.high_price::float AS high,
          last_bar.low_price::float AS low,
          last_bar.close_price::float AS close,
          last_bar.volume::float AS volume
        FROM stocks s
        LEFT JOIN LATERAL (
          SELECT trade_date, open_price, high_price, low_price, close_price, volume
          FROM daily_ohlcv d
          WHERE d.stock_code = s.stock_code
          ORDER BY d.trade_date DESC
          LIMIT 1
        ) last_bar ON TRUE
        WHERE s.is_active = TRUE
        ORDER BY last_bar.trade_date ASC NULLS FIRST, s.stock_code
      ` as unknown as DatabaseFreshnessRow[]
    : [];

  const assessed = calendar.expectedDate
    ? assessFreshnessRows(rows, calendar.expectedDate, todayDate)
    : [];
  const counts = Object.fromEntries(
    STATUS_ORDER.map((status) => [status, assessed.filter((row) => row.status === status).length]),
  ) as Record<FreshnessStatus, number>;
  const latestActualDate = assessed.reduce<string | null>(
    (latest, row) => row.latestDate && (!latest || row.latestDate > latest) ? row.latestDate : latest,
    null,
  );
  const exceptions = assessed.filter((row) => row.status !== "FRESH" && row.status !== "CURRENT_SESSION_UNCONFIRMED").slice(0, 150);
  const latestDailyRun = etlRuns.find((run) => run.processName === "yahoo_eod");

  return (
    <main className="wide">
      <h1>Data Freshness Monitor</h1>
      <p className="muted lead">
        Pemeriksaan read-only berdasarkan sesi perdagangan BEI terakhir yang sudah selesai,
        bukan sekadar membandingkan saham dengan tanggal maksimum di database.
      </p>

      <section className="dashboard-hero">
        <div className="dashboard-date freshness-date">
          <small className="muted">Tanggal perdagangan target</small>
          <b>{calendar.expectedDate ?? "Kalender belum tersedia"}</b>
          <small className="muted">Target EOD berdasarkan cut-off 20:00 WIB</small>
        </div>
        <div className="dashboard-date freshness-date">
          <small className="muted">Tanggal candle aktual terbaru</small>
          <b>{latestActualDate ?? "Belum ada data"}</b>
          <small className="muted">Maksimum trade_date pada saham aktif</small>
        </div>
      </section>

      {!calendar.expectedDate ? (
        <section className="dashboard-disclaimer">
          <b>Penilaian freshness dihentikan.</b> {calendar.reason}
          Kalender harus ditinjau dan ditambahkan sebelum sistem menilai tanggal perdagangan di tahun tersebut.
          Tidak ada asumsi bahwa setiap hari kerja adalah hari bursa.
        </section>
      ) : (
        <>

          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Pemantauan ETL Yahoo EOD</h2>
                <p className="muted">Riwayat eksekusi dan status batch. Jadwal Production: 18:00 WIB, Senin–Jumat. {latestDailyRun ? `Eksekusi harian terakhir: ${latestDailyRun.runDate} (${latestDailyRun.status}).` : "Belum ada eksekusi harian tercatat; menunggu jadwal cron berikutnya."}</p>
              </div>
            </div>
            {etlRuns.length === 0 ? (
              <p className="empty">Belum ada catatan eksekusi ETL.</p>
            ) : (
              <div className="scroll">
                <table>
                  <thead><tr><th>Tanggal</th><th>Proses</th><th>Status</th><th className="num">Diminta</th><th className="num">Berhasil</th><th className="num">Gagal</th><th>Mulai (WIB)</th><th>Selesai (WIB)</th></tr></thead>
                  <tbody>{etlRuns.map((run, index) => (
                    <tr key={`${run.processName}-${run.runDate}-${index}`}>
                      <td>{run.runDate}</td>
                      <td>{run.processName === "yahoo_eod" ? "Harian" : "Bootstrap"}</td>
                      <td><span className={run.status === "SUCCESS" ? "tag ok" : "tag warn"}>{run.status}</span></td>
                      <td className="num">{formatNumber(run.stocksTotal)}</td>
                      <td className="num">{formatNumber(run.stocksSuccess)}</td>
                      <td className="num">{formatNumber(run.stocksFailed)}</td>
                      <td>{run.startedAtWib}</td>
                      <td>{run.finishedAtWib ?? "Berjalan / belum selesai"}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
            <div className="dashboard-subsection">
              <h3>Status proses terakhir</h3>
              {jobStates.length === 0 ? (
                <p className="muted">Belum ada state proses tersimpan.</p>
              ) : (
                <div className="scroll">
                  <table>
                    <thead><tr><th>Tanggal</th><th>Proses</th><th>Status</th><th className="num">Progress</th><th>Pembaruan terakhir (WIB)</th><th>Catatan</th></tr></thead>
                    <tbody>{jobStates.map((job) => (
                      <tr key={`${job.processName}-${job.runDate}`}>
                        <td>{job.runDate}</td>
                        <td>{job.processName === "yahoo_eod" ? "Harian" : "Bootstrap"}</td>
                        <td><span className={job.status === "completed" ? "tag ok" : "tag warn"}>{job.status}</span></td>
                        <td className="num">{formatNumber(job.cursorPosition)} / {formatNumber(job.totalStocks)}</td>
                        <td>{job.updatedAtWib}</td>
                        <td>{job.lastError ?? job.completedAtWib ?? "–"}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
            </div>
            <div className="dashboard-subsection">
              <h3>Peringatan batch terakhir</h3>
              {batchWarnings.length === 0 ? (
                <p className="muted">Tidak ada peringatan batch tercatat.</p>
              ) : (
                <div className="scroll">
                  <table>
                    <thead><tr><th>Tanggal</th><th>Batch</th><th>Status</th><th className="num">Berhasil</th><th className="num">Gagal</th><th>Catatan</th></tr></thead>
                    <tbody>{batchWarnings.map((warning, index) => (
                      <tr key={`${warning.processName}-${warning.runDate}-${index}`}>
                        <td>{warning.runDate}</td>
                        <td>{warning.processName === "yahoo_eod_batch" ? "Harian" : "Bootstrap"}</td>
                        <td><span className="tag warn">{warning.status}</span></td>
                        <td className="num">{formatNumber(warning.stocksSuccess)} / {formatNumber(warning.stocksTotal)}</td>
                        <td className="num">{formatNumber(warning.stocksFailed)}</td>
                        <td>{warning.errorMessage ?? "–"}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
              <p className="muted">Ticker tanpa data Yahoo dan candle invalid yang dilewati ditampilkan sebagai peringatan kualitas sumber, bukan otomatis dianggap request gagal.</p>
            </div>
          </section>

          <section className="metric-grid freshness-grid" aria-label="Status kesegaran data">
            <div className="metric-card"><small>Segar dan valid</small><b className="pos">{counts.FRESH}</b><span className="muted">Tanggal target, volume positif, OHLC valid</span></div>
            <div className="metric-card"><small>Volume nol</small><b className="warn">{counts.ZERO_VOLUME}</b><span className="muted">Tersimpan, bukan sesi aktif Policy A</span></div>
            <div className="metric-card"><small>Tidak ada tanggal target</small><b className="warn">{counts.MISSING_EXPECTED_DATE}</b><span className="muted">Candle terakhir lebih lama dari target</span></div>
            <div className="metric-card"><small>Belum punya histori</small><b>{counts.NO_HISTORY}</b><span className="muted">Tidak ada candle sama sekali</span></div>
            <div className="metric-card"><small>Candle tidak valid</small><b className="warn">{counts.INVALID_BAR}</b><span className="muted">Volume atau geometri OHLC bermasalah</span></div>
            <div className="metric-card"><small>Sesi hari ini (sementara)</small><b>{counts.CURRENT_SESSION_UNCONFIRMED}</b><span className="muted">Belum dinilai final sebelum 20:00 WIB</span></div>
            <div className="metric-card"><small>Data tanggal masa depan</small><b className="warn">{counts.FUTURE_DATA}</b><span className="muted">Tanggal candle melewati tanggal lokal hari ini</span></div>
            <div className="metric-card"><small>Saham aktif di master</small><b>{assessed.length}</b><span className="muted">Cakupan database saat ini, bukan seluruh BEI</span></div>
            <div className="metric-card"><small>Perlu pemeriksaan</small><b>{assessed.length - counts.FRESH - counts.CURRENT_SESSION_UNCONFIRMED}</b><span className="muted">Tidak termasuk sesi hari ini yang masih sementara</span></div>
          </section>

          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Ringkasan status</h2>
                <p className="muted">Status dihitung per saham aktif terhadap tanggal target {calendar.expectedDate}.</p>
              </div>
            </div>
            <div className="scroll">
              <table>
                <thead><tr><th>Status</th><th className="num">Jumlah saham</th><th>Definisi</th></tr></thead>
                <tbody>
                  {STATUS_ORDER.map((status) => (
                    <tr key={status}>
                      <td><span className={status === "FRESH" ? "tag ok" : status === "NO_HISTORY" || status === "CURRENT_SESSION_UNCONFIRMED" ? "tag" : "tag warn"}>{STATUS_LABELS[status]}</span></td>
                      <td className="num">{counts[status]}</td>
                      <td className="muted">
                        {status === "FRESH" ? "Tanggal tepat, volume > 0, OHLC valid." :
                          status === "ZERO_VOLUME" ? "Tanggal tepat, volume = 0; tidak dihitung sebagai sesi aktif." :
                          status === "MISSING_EXPECTED_DATE" ? "Candle terakhir sebelum tanggal target." :
                          status === "NO_HISTORY" ? "Saham aktif tanpa candle historis." :
                          status === "INVALID_BAR" ? "OHLC kosong/tidak positif/tidak konsisten atau volume negatif." :
                          status === "CURRENT_SESSION_UNCONFIRMED" ? "Candle bertanggal hari ini; menunggu cut-off pemeriksaan EOD 20:00 WIB." :
                          "Tanggal candle melewati tanggal lokal hari ini."}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="dashboard-section">
            <div className="section-heading">
              <div>
                <h2>Daftar saham yang perlu pemeriksaan</h2>
                <p className="muted">Maksimum 150 baris pertama; urut berdasarkan tanggal candle paling lama.</p>
              </div>
            </div>
            {exceptions.length === 0 ? (
              <p className="empty">Semua saham aktif memenuhi tanggal target dan validasi candle.</p>
            ) : (
              <div className="scroll">
                <table>
                  <thead><tr><th>Kode</th><th>Nama</th><th>Tanggal terakhir</th><th>Volume</th><th>Status</th></tr></thead>
                  <tbody>{exceptions.map((row) => (
                    <tr key={row.code}>
                      <td><b>{row.code}</b></td>
                      <td>{row.name}</td>
                      <td>{row.latestDate ?? "–"}</td>
                      <td className="num">{formatNumber(row.volume)}</td>
                      <td><span className="tag warn">{STATUS_LABELS[row.status]}</span></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <p className="dashboard-disclaimer">
        Sumber kalender: {calendar.announcement ?? "belum tersedia"}.
        {" "}{calendar.sourceUrl ? <a href={calendar.sourceUrl} target="_blank" rel="noreferrer">Dokumen kalender / referensi</a> : null}
        {" "}Cakupan kalender yang ditinjau saat ini hanya 2026–2027; kalender 2027 ditranskripsikan dari pengumuman BEI dan diverifikasi silang dengan dua publikasi sekunder.
        Sesi hari ini tetap berstatus sementara sampai cut-off pemeriksaan EOD pukul 20:00 WIB agar jadwal ETL 18:00 WIB memiliki waktu untuk selesai.
        Status freshness tidak membuktikan status suspensi atau kelengkapan seluruh saham BEI.
        Halaman ini hanya menjalankan SELECT; tidak menjalankan ETL dan tidak mengubah database.
      </p>
    </main>
  );
}
