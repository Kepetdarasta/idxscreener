import { sql } from "@/lib/db";

export const dynamic = "force-dynamic";

type FreshnessRow = {
  code: string;
  name: string;
  latestDate: string | null;
  volume: number | null;
  globalDate: string;
};

export default async function DataHealth() {
  const result = await sql`
    WITH global_date AS (
      SELECT MAX(trade_date) AS latest_date FROM daily_ohlcv
    )
    SELECT
      s.stock_code AS code,
      s.stock_name AS name,
      to_char(last_bar.trade_date, 'YYYY-MM-DD') AS "latestDate",
      last_bar.volume::float AS volume,
      to_char(g.latest_date, 'YYYY-MM-DD') AS "globalDate"
    FROM stocks s
    CROSS JOIN global_date g
    LEFT JOIN LATERAL (
      SELECT trade_date, volume
      FROM daily_ohlcv d
      WHERE d.stock_code = s.stock_code
      ORDER BY trade_date DESC
      LIMIT 1
    ) last_bar ON TRUE
    WHERE s.is_active = TRUE
    ORDER BY last_bar.trade_date ASC NULLS FIRST, s.stock_code
  ` as unknown as FreshnessRow[];

  const globalDate = result[0]?.globalDate ?? null;
  const noHistory = result.filter((r) => !r.latestDate);
  const currentPositive = result.filter((r) => !!globalDate && r.latestDate === globalDate && (r.volume ?? 0) > 0);
  const currentZero = result.filter((r) => !!globalDate && r.latestDate === globalDate && (r.volume ?? 0) <= 0);
  const behind = result.filter((r) => !!r.latestDate && r.latestDate !== globalDate);
  const distribution = new Map<string, number>();
  for (const r of result) {
    if (r.latestDate) distribution.set(r.latestDate, (distribution.get(r.latestDate) ?? 0) + 1);
  }
  const dates = [...distribution.entries()].sort(([a], [b]) => b.localeCompare(a)).slice(0, 12);

  return (
    <main className="wide">
      <h1>Data Freshness Monitor</h1>
      <p className="muted lead">Pemantauan read-only atas candle terakhir setiap saham aktif. Tanggal global adalah tanggal perdagangan terbaru yang ditemukan di database, bukan asumsi kalender bursa.</p>

      <section className="dashboard-date freshness-date">
        <small className="muted">Tanggal candle global terbaru</small>
        <b>{globalDate ?? "Belum ada data"}</b>
        <small className="muted">Sumber: stocks + daily_ohlcv · query read-only</small>
      </section>

      <section className="metric-grid freshness-grid" aria-label="Status kesegaran data">
        <div className="metric-card"><small>Saham aktif di master</small><b>{result.length}</b><span className="muted">Bukan klaim cakupan penuh BEI</span></div>
        <div className="metric-card"><small>Terbaru & volume positif</small><b className="pos">{currentPositive.length}</b><span className="muted">Memenuhi syarat candle dasar Policy A</span></div>
        <div className="metric-card"><small>Terbaru & volume nol</small><b className="warn">{currentZero.length}</b><span className="muted">Disimpan, tidak dihitung sesi aktif</span></div>
        <div className="metric-card"><small>Tertinggal dari tanggal global</small><b className="warn">{behind.length}</b><span className="muted">Perlu pemeriksaan ingestion</span></div>
        <div className="metric-card"><small>Belum punya histori</small><b>{noHistory.length}</b><span className="muted">Belum ada candle di daily_ohlcv</span></div>
        <div className="metric-card"><small>Total candle terbaru terpetakan</small><b>{result.length - noHistory.length}</b><span className="muted">Satu observasi terakhir per saham</span></div>
      </section>

      <section className="dashboard-section">
        <div className="section-heading">
          <div><h2>Distribusi tanggal terakhir</h2><p className="muted">Jumlah saham berdasarkan tanggal candle paling baru per kode.</p></div>
        </div>
        {dates.length === 0 ? <p className="empty">Belum ada candle di database.</p> : (
          <div className="scroll">
            <table>
              <thead><tr><th>Tanggal candle</th><th className="num">Jumlah saham</th><th>Status</th></tr></thead>
              <tbody>{dates.map(([date, count]) => (
                <tr key={date}>
                  <td>{date}</td><td className="num">{count}</td>
                  <td>{date === globalDate ? <span className="tag ok">Tanggal global terbaru</span> : <span className="tag warn">Sebelum tanggal global</span>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>

      <section className="dashboard-section">
        <div className="section-heading">
          <div><h2>Perlu pemeriksaan</h2><p className="muted">Saham tertinggal atau belum memiliki histori. Daftar dibatasi 100 baris pertama.</p></div>
        </div>
        {behind.length + noHistory.length === 0 ? <p className="empty">Tidak ada saham tertinggal atau tanpa histori menurut tanggal global saat ini.</p> : (
          <div className="scroll">
            <table>
              <thead><tr><th>Kode</th><th>Nama</th><th>Tanggal terakhir</th><th>Status</th></tr></thead>
              <tbody>{[...noHistory, ...behind].slice(0, 100).map((r) => (
                <tr key={r.code}>
                  <td><b>{r.code}</b></td><td>{r.name}</td><td>{r.latestDate ?? "–"}</td>
                  <td>{!r.latestDate ? <span className="tag warn">Tidak ada histori</span> : <span className="tag warn">Tertinggal</span>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>

      <p className="dashboard-disclaimer">Catatan interpretasi: tanggal global hanya pembanding internal dari tanggal maksimum di daily_ohlcv. Saham yang tertinggal belum tentu gagal ETL; bisa dipengaruhi suspensi, IPO, atau tidak adanya transaksi. Pemeriksaan kalender bursa dan status listing diperlukan sebelum menyimpulkan kegagalan data. Halaman ini tidak menjalankan ETL, tidak mengubah database, dan tidak menganggap volume nol sebagai sesi aktif.</p>
    </main>
  );
}
