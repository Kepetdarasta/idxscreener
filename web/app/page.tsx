import Link from "next/link";
import { getMarketDataStatus, getStockRows } from "@/lib/data";
import { getLatestCompletedIdxTradingDate, isMarketDataStale } from "@/lib/idx-freshness";
import { idr, pct } from "@/lib/format";
import { PHASE_ORDER, phaseOf } from "@/lib/phases";

export const revalidate = 900;

const MODULES = [
  { title: "Siklus ADMD", detail: "Akumulasi, mark up, distribusi, dan mark down berbasis harga dan volume.", status: "Tersedia · heuristik", href: "/siklus" },
  { title: "Data Freshness Monitor", detail: "Tanggal candle terakhir, volume nol, data tertinggal, dan saham tanpa histori.", status: "Tersedia · read-only", href: "/data-health" },
  { title: "Swing & Cross MA", detail: "Ditangguhkan sampai sumber histori, harga, dan status posisi dapat direkonsiliasi.", status: "Belum masuk MVP · validasi data", href: null },
  { title: "Kombinasi indikator", detail: "Ranking gabungan ADMD + Swing dari OHLCV Neon dengan skor dan alasan yang dapat ditelusuri.", status: "Tersedia · ranking heuristik", href: "/kombinasi" },
  { title: "Fundamental analysis", detail: "Laporan keuangan, pertumbuhan, profitabilitas, dan kualitas bisnis.", status: "Belum tersedia", href: null },
  { title: "Financial ratio & valuation", detail: "Rasio sektoral, valuasi, dan perbandingan harga wajar.", status: "Belum tersedia", href: null },
  { title: "Foreign flow & broker summary", detail: "Arus investor asing dan aktivitas broker dengan sumber data terverifikasi.", status: "Menunggu sumber data", href: null },
  { title: "Portfolio tracking", detail: "Kepemilikan, transaksi, biaya, P/L, dan risiko portofolio.", status: "Belum tersedia", href: null },
];

export default async function Home() {
  const [{ rows, screenDate }, marketData] = await Promise.all([getStockRows(), getMarketDataStatus()]);
  const calendar = getLatestCompletedIdxTradingDate(new Date());
  const freshnessMismatch = isMarketDataStale(marketData.latestCandleDate, calendar.expectedDate);
  const signals = rows.filter((r) => r.phase);
  const counts = Object.fromEntries(PHASE_ORDER.map((phase) => [phase, signals.filter((r) => r.phase === phase).length]));
  const leaders = [...signals].sort((a, b) => (b.score ?? -1) - (a.score ?? -1)).slice(0, 8);

  return (
    <main className="wide dashboard">
      <section className="dashboard-hero">
        <div>
          <p className="eyebrow">HYBRID INVESTMENT & SWING SCREENER</p>
          <h1>Ringkasan pasar saham Indonesia</h1>
          <p className="muted lead">Satu tempat untuk menyaring saham, membaca fase harga-volume, dan memantau setup swing. Data bersifat akhir hari, bukan real-time.</p>
        </div>
        <div className="dashboard-date">
          <small className="muted">Tanggal screening</small>
          <b>{screenDate ?? "Belum tersedia"}</b>
          <small className="muted">Sumber harga mengikuti pipeline data yang aktif.</small>
        </div>
      </section>

      {freshnessMismatch ? (
        <section className="dashboard-disclaimer freshness-alert" role="alert">
          <b>Data belum mencapai sesi perdagangan terakhir.</b>
          <p>
            Tanggal candle terbaru: <b>{marketData.latestCandleDate ?? "Belum tersedia"}</b>.
            {" "}Target sesi BEI terakhir yang sudah selesai: <b>{calendar.expectedDate}</b>.
            {" "}Hanya {marketData.positiveVolumeStocksOnLatestDate} saham yang memiliki volume positif pada tanggal candle terbaru.
            {" "}Sinyal dan harga di bawah ini tidak boleh dianggap sebagai kondisi pasar terkini.
          </p>
          <Link href="/data-health">Periksa rincian kualitas dan kesegaran data →</Link>
        </section>
      ) : (
        <p className="dashboard-disclaimer">
          Candle terakhir: <b>{marketData.latestCandleDate ?? "Belum tersedia"}</b>.
          {" "}Saham dengan volume positif pada tanggal tersebut: <b>{marketData.positiveVolumeStocksOnLatestDate}</b>.
        </p>
      )}

      <section className="metric-grid" aria-label="Ringkasan data">
        <div className="metric-card"><small>Saham dalam master aktif</small><b>{rows.length}</b><span className="muted">Bukan jumlah seluruh saham BEI</span></div>
        <div className="metric-card"><small>Saham dengan sinyal ADMD</small><b>{signals.length}</b><span className="muted">Pada tanggal screening terakhir</span></div>
        <div className="metric-card"><small>Akumulasi</small><b>{counts.accumulation ?? 0}</b><span className="muted">Fase harga-volume</span></div>
        <div className="metric-card"><small>Mark Up</small><b>{counts.markup ?? 0}</b><span className="muted">Fase harga-volume</span></div>
      </section>

      <section className="dashboard-section">
        <div className="section-heading">
          <div><h2>Modul analisis</h2><p className="muted">Status kemampuan berdasarkan implementasi yang tersedia saat ini.</p></div>
        </div>
        <div className="module-grid">
          {MODULES.map((m) => (
            <article className={`module-card ${m.href ? "module-live" : "module-pending"}`} key={m.title}>
              <div className="module-card-top"><h3>{m.title}</h3><span className="module-status">{m.status}</span></div>
              <p>{m.detail}</p>
              {m.href ? <Link href={m.href}>Buka modul <span aria-hidden="true">→</span></Link> : <span className="muted module-foot">Belum menjadi dasar keputusan screening</span>}
            </article>
          ))}
        </div>
      </section>

      <section className="dashboard-section">
        <div className="section-heading">
          <div><h2>Sinyal ADMD teratas</h2><p className="muted">Diurutkan berdasarkan skor heuristik, bukan probabilitas keuntungan.</p></div>
          <Link href="/siklus">Lihat seluruh sinyal →</Link>
        </div>
        {leaders.length === 0 ? <p className="empty">Belum ada sinyal ADMD pada tanggal screening terakhir.</p> : (
          <div className="scroll">
            <table>
              <thead><tr><th>Saham</th><th>Sektor</th><th>Fase</th><th className="num">Harga</th><th className="num">Perubahan</th><th className="num">Skor</th></tr></thead>
              <tbody>{leaders.map((r) => (
                <tr key={r.code}>
                  <td><Link href={`/stocks/${r.code}`}><b>{r.code}</b></Link><small className="muted">{r.name}</small></td>
                  <td>{r.sector ?? "–"}</td>
                  <td><i className="dot" style={{ background: phaseOf(r.phase).color }} />{phaseOf(r.phase).label}</td>
                  <td className="num">{idr(r.close)}</td>
                  <td className={`num ${(r.chg ?? 0) >= 0 ? "pos" : "neg"}`}>{pct(r.chg)}</td>
                  <td className="num">{r.score ?? "–"}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>

      <p className="dashboard-disclaimer">Catatan cakupan: dashboard menampilkan saham yang saat ini tersedia di master database. Rekonsiliasi dan verifikasi seluruh saham biasa BEI masih berlangsung; angka di atas tidak boleh dianggap sebagai cakupan penuh bursa. Fase dan skor teknikal bukan rekomendasi investasi.</p>
    </main>
  );
}
