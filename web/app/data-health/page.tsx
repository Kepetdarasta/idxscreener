import { sql } from "@/lib/db";
import {
  assessFreshnessRows,
  getLatestCompletedIdxTradingDate,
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

const STATUS_LABELS: Record<FreshnessStatus, string> = {
  FRESH: "Segar",
  ZERO_VOLUME: "Volume nol",
  MISSING_EXPECTED_DATE: "Tidak ada candle tanggal target",
  NO_HISTORY: "Belum ada histori",
  INVALID_BAR: "Candle tidak valid",
  FUTURE_DATA: "Tanggal data di masa depan",
};

const STATUS_ORDER: FreshnessStatus[] = [
  "FRESH",
  "ZERO_VOLUME",
  "MISSING_EXPECTED_DATE",
  "NO_HISTORY",
  "INVALID_BAR",
  "FUTURE_DATA",
];

function formatNumber(value: number | null): string {
  return value === null ? "–" : new Intl.NumberFormat("id-ID").format(value);
}

export default async function DataHealth() {
  const calendar = getLatestCompletedIdxTradingDate(new Date());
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
    ? assessFreshnessRows(rows, calendar.expectedDate)
    : [];
  const counts = Object.fromEntries(
    STATUS_ORDER.map((status) => [status, assessed.filter((row) => row.status === status).length]),
  ) as Record<FreshnessStatus, number>;
  const latestActualDate = assessed.reduce<string | null>(
    (latest, row) => row.latestDate && (!latest || row.latestDate > latest) ? row.latestDate : latest,
    null,
  );
  const exceptions = assessed.filter((row) => row.status !== "FRESH").slice(0, 150);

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
          <small className="muted">Sesi terakhir sebelum tanggal hari ini (WIB)</small>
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
          <section className="metric-grid freshness-grid" aria-label="Status kesegaran data">
            <div className="metric-card"><small>Segar dan valid</small><b className="pos">{counts.FRESH}</b><span className="muted">Tanggal target, volume positif, OHLC valid</span></div>
            <div className="metric-card"><small>Volume nol</small><b className="warn">{counts.ZERO_VOLUME}</b><span className="muted">Tersimpan, bukan sesi aktif Policy A</span></div>
            <div className="metric-card"><small>Tidak ada tanggal target</small><b className="warn">{counts.MISSING_EXPECTED_DATE}</b><span className="muted">Candle terakhir lebih lama dari target</span></div>
            <div className="metric-card"><small>Belum punya histori</small><b>{counts.NO_HISTORY}</b><span className="muted">Tidak ada candle sama sekali</span></div>
            <div className="metric-card"><small>Candle tidak valid</small><b className="warn">{counts.INVALID_BAR}</b><span className="muted">Volume atau geometri OHLC bermasalah</span></div>
            <div className="metric-card"><small>Data tanggal masa depan</small><b className="warn">{counts.FUTURE_DATA}</b><span className="muted">Tanggal candle melewati target</span></div>
            <div className="metric-card"><small>Saham aktif di master</small><b>{assessed.length}</b><span className="muted">Cakupan database saat ini, bukan seluruh BEI</span></div>
            <div className="metric-card"><small>Perlu pemeriksaan</small><b>{assessed.length - counts.FRESH}</b><span className="muted">Seluruh status selain FRESH</span></div>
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
                      <td><span className={status === "FRESH" ? "tag ok" : status === "NO_HISTORY" ? "tag" : "tag warn"}>{STATUS_LABELS[status]}</span></td>
                      <td className="num">{counts[status]}</td>
                      <td className="muted">
                        {status === "FRESH" ? "Tanggal tepat, volume > 0, OHLC valid." :
                          status === "ZERO_VOLUME" ? "Tanggal tepat, volume = 0; tidak dihitung sebagai sesi aktif." :
                          status === "MISSING_EXPECTED_DATE" ? "Candle terakhir sebelum tanggal target." :
                          status === "NO_HISTORY" ? "Saham aktif tanpa candle historis." :
                          status === "INVALID_BAR" ? "OHLC kosong/tidak positif/tidak konsisten atau volume negatif." :
                          "Tanggal candle melewati tanggal target."}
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
        Tanggal target sengaja mengecualikan hari ini agar sesi yang masih berlangsung tidak ditandai gagal sebelum data EOD tersedia.
        Status freshness tidak membuktikan status suspensi atau kelengkapan seluruh saham BEI.
        Halaman ini hanya menjalankan SELECT; tidak menjalankan ETL dan tidak mengubah database.
      </p>
    </main>
  );
}
