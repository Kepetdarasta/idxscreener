import Link from "next/link";
import { getCombinedRanking, CombinedCategory } from "@/lib/combined";
import { idr } from "@/lib/format";

export const revalidate = 900;

type SearchParams = { view?: string; q?: string; sector?: string; admd?: string; page?: string; size?: string };
const ORDER: CombinedCategory[] = ["konfirmasi_kuat", "konfirmasi_awal", "pantau", "waspada"];
const CATEGORIES: Record<CombinedCategory, { label: string; description: string }> = {
  konfirmasi_kuat: { label: "Konfirmasi kuat", description: "Skor minimal 75, ADMD Mark Up + Swing bullish terkonfirmasi, struktur bullish dan harga di atas MA50." },
  konfirmasi_awal: { label: "Konfirmasi awal", description: "Skor minimal 60, ADMD dan Swing bullish, tanpa konflik struktur/tren bearish." },
  pantau: { label: "Pantau", description: "Skor minimal 45 dengan setidaknya satu sinyal bullish dan tanpa konflik struktur/tren bearish." },
  waspada: { label: "Waspada", description: "Skor belum memenuhi ambang kandidat atau terdapat peringatan bearish." },
};
const tagClass: Record<CombinedCategory, string> = {
  konfirmasi_kuat: "tag ok", konfirmasi_awal: "tag", pantau: "tag", waspada: "tag warn",
};
const signalLabel = (signal: string | null) => signal ? signal.replaceAll("_", " ") : "–";
const structureLabel = (value: string) => ({
  bullish: "Bullish HH/HL", bearish: "Bearish LH/LL", range: "Range / campuran", insufficient: "Belum cukup data",
}[value] ?? value);
const zoneLabel = (value: string) => ({
  discount: "Discount", equilibrium: "Equilibrium", premium: "Premium", insufficient: "Belum cukup data",
}[value] ?? value);

function href(params: SearchParams, page: number, view?: string | null) {
  const query = new URLSearchParams();
  if (params.q) query.set("q", params.q);
  if (params.sector) query.set("sector", params.sector);
  if (params.admd) query.set("admd", params.admd);
  if (params.size && params.size !== "25") query.set("size", params.size);
  if (view) query.set("view", view);
  if (page > 1) query.set("page", String(page));
  const value = query.toString();
  return value ? `/kombinasi?${value}` : "/kombinasi";
}

export default async function Kombinasi({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  const { rows: allRows, asOfDate, activeMasterTickers, loadedTickers, eligibleTickers } = await getCombinedRanking();
  const sectorCoverage = allRows.filter((row) => row.sector).length;
  const unclassifiedEligible = Math.max(0, eligibleTickers - sectorCoverage);
  const selected = params.view && ORDER.includes(params.view as CombinedCategory) ? params.view as CombinedCategory : null;
  const q = (params.q ?? "").trim().slice(0, 60);
  const sectors = [...new Set(allRows.map((row) => row.sector).filter((sector): sector is string => Boolean(sector)))].sort();
  const sector = params.sector && sectors.includes(params.sector) ? params.sector : "";
  const admdOptions = ["Akumulasi", "Mark Up", "Distribusi", "Mark Down", "none"];
  const admd = params.admd && admdOptions.includes(params.admd) ? params.admd : "";
  const requestedSize = Number(params.size);
  const pageSize = [25, 50, 100].includes(requestedSize) ? requestedSize : 25;
  const needle = q.toLocaleLowerCase("id-ID");
  const counts = Object.fromEntries(ORDER.map((category) => [
    category, allRows.filter((row) => row.category === category).length,
  ])) as Record<CombinedCategory, number>;
  const filtered = allRows.filter((row) =>
    (!selected || row.category === selected) &&
    (!sector || row.sector === sector) &&
    (!admd || (admd === "none" ? !row.admdStatus : row.admdStatus === admd)) &&
    (!needle || row.ticker.toLocaleLowerCase("id-ID").includes(needle) || row.name.toLocaleLowerCase("id-ID").includes(needle))
  );
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const requestedPage = Number.parseInt(params.page ?? "1", 10);
  const page = Number.isFinite(requestedPage) ? Math.min(Math.max(requestedPage, 1), totalPages) : 1;
  const start = (page - 1) * pageSize;
  const rows = filtered.slice(start, start + pageSize);
  const firstRow = filtered.length ? start + 1 : 0;
  const lastRow = Math.min(start + pageSize, filtered.length);

  return (
    <main className="wide">
      <h1>Hybrid Stock Screener</h1>
      <p className="muted lead">
        Pemeringkatan seluruh saham eligible dengan kombinasi Wyckoff ADMD, Swing Setup, Market Structure, SMC, tren, momentum, dan volume.
        {asOfDate ? ` · tanggal screening ${asOfDate}` : ""}
      </p>

      <div className="rule">
        <p><b>Cakupan:</b> {eligibleTickers} saham eligible dari {loadedTickers} saham aktif yang memiliki histori OHLCV; master aktif saat ini {activeMasterTickers} saham.</p>
        <p><b>Kelengkapan sektor:</b> {sectorCoverage} dari {eligibleTickers} saham eligible memiliki klasifikasi sektor; {unclassifiedEligible} saham belum terklasifikasi. Saham tanpa sektor tetap tampil pada pilihan Semua sektor, tetapi tidak masuk hasil filter sektor tertentu.</p>
        <p><b>Policy A:</b> hanya candle valid dengan volume positif tepat pada tanggal screening yang masuk peringkat. Candle volume nol tetap disimpan, tetapi tidak dihitung sebagai sesi indikator.</p>
        <p><b>Skor 0–100:</b> ADMD 20, Swing 20, tren MA50 15, struktur HH/HL atau LH/LL 15, zona SMC 10, momentum 10, dan konfirmasi volume 10. Skor adalah prioritas heuristik, bukan probabilitas return.</p>
        <p><b>Catatan SMC:</b> zona Premium/Discount/Equilibrium adalah proxy posisi harga terhadap rentang high–low 60 sesi. Market Structure memakai pivot high/low yang telah terkonfirmasi; bukan klaim membaca order flow institusional, order block, atau liquidity sweep.</p>
      </div>

      <div className="cards">
        <Link href={href(params, 1, null)} className={`card ${!selected ? "on" : ""}`}><small>Semua saham eligible</small><b>{allRows.length}</b></Link>
        {ORDER.map((category) => (
          <Link key={category} href={href(params, 1, category)} className={`card ${selected === category ? "on" : ""}`}>
            <small>{CATEGORIES[category].label}</small>
            <b className={category === "waspada" && counts[category] ? "warn" : ""}>{counts[category]}</b>
          </Link>
        ))}
      </div>

      <form className="stock-browser-controls" action="/kombinasi" method="get">
        {selected && <input type="hidden" name="view" value={selected} />}
        <label className="stock-search">
          <span>Cari saham</span>
          <input type="search" name="q" value={q} placeholder="Kode atau nama perusahaan" maxLength={60} />
        </label>
        <label>
          <span>Sektor</span>
          <select name="sector" defaultValue={sector}>
            <option value="">Semua sektor</option>
            {sectors.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        <label>
          <span>Status ADMD</span>
          <select name="admd" defaultValue={admd}>
            <option value="">Semua status ADMD</option>
            <option value="Akumulasi">Akumulasi</option>
            <option value="Mark Up">Mark Up</option>
            <option value="Distribusi">Distribusi</option>
            <option value="Mark Down">Mark Down</option>
            <option value="none">Tanpa sinyal ADMD</option>
          </select>
        </label>
        <label>
          <span>Baris per halaman</span>
          <select name="size" defaultValue={String(pageSize)}>
            <option value="25">25 saham</option><option value="50">50 saham</option><option value="100">100 saham</option>
          </select>
        </label>
        <button type="submit" className="stock-search-submit">Terapkan</button>
        {(q || sector || admd || selected || pageSize !== 25) && <Link className="chip reset" href="/kombinasi">Reset</Link>}
      </form>

      {selected && <p className="muted">{CATEGORIES[selected].description}</p>}
      <div className="stock-browser-summary">
        <p className="count">Menampilkan <b>{firstRow}–{lastRow}</b> dari <b>{filtered.length}</b> hasil
          {q ? <> untuk pencarian <b>“{q}”</b></> : null}
          {sector ? <> pada sektor <b>{sector}</b></> : null}
          {admd ? <> dengan status ADMD <b>{admd === "none" ? "Tanpa sinyal" : admd}</b></> : null}.
        </p>
        <span className="muted stock-page-indicator">Halaman {page} dari {totalPages}</span>
      </div>

      {rows.length === 0 ? (
        <p className="empty">{asOfDate ? "Tidak ada saham yang sesuai dengan filter." : "Data OHLCV belum tersedia."}</p>
      ) : (
        <div className="scroll stock-table-wrap">
          <table>
            <thead><tr>
              <th className="num">Rank</th><th>Kategori</th><th>Saham</th><th>Status ADMD</th><th>Swing</th>
              <th>Struktur</th><th>Zona SMC</th><th className="num">Momentum 20s</th>
              <th className="num">Vol / avg20</th><th className="num">Skor / 100</th>
              <th className="num">Harga</th><th className="num">Stop</th><th className="num">Target</th><th>Tren</th>
            </tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.ticker}>
                  <td className="num">{row.rank}</td>
                  <td><span className={tagClass[row.category]}>{CATEGORIES[row.category].label}</span></td>
                  <td><Link href={`/stocks/${row.ticker}`}><b>{row.ticker}</b></Link><small className="muted">{row.name}{row.sector ? ` · ${row.sector}` : ""}</small></td>
                  <td>{row.admdStatus ? <>{signalLabel(row.admdStatus)}<small className="muted">{row.admdStrength?.toFixed(1)}/10</small></> : <span className="muted">Tanpa sinyal</span>}</td>
                  <td>{row.swingSignal ? <>{signalLabel(row.swingSignal)}<small className="muted">{row.swingStrength?.toFixed(1)}/10</small></> : "–"}</td>
                  <td>{structureLabel(row.marketStructure)}</td>
                  <td>{zoneLabel(row.smcZone)}{row.rangePosition != null ? <small className="muted">{(row.rangePosition * 100).toFixed(0)}% dari low–high 60s</small> : null}</td>
                  <td className="num">{row.momentum20 != null ? `${row.momentum20 >= 0 ? "+" : ""}${row.momentum20.toFixed(1)}%` : "–"}</td>
                  <td className="num">{row.volumeRatio20 != null ? `${row.volumeRatio20.toFixed(2)}x` : "–"}</td>
                  <td className="num"><b>{row.score.toFixed(1)}</b><small className="muted">ADMD {row.scoreBreakdown.admd.toFixed(1)} · Swing {row.scoreBreakdown.swing.toFixed(1)} · Tren {row.scoreBreakdown.trend} · Struktur {row.scoreBreakdown.structure} · SMC {row.scoreBreakdown.smc} · Momentum {row.scoreBreakdown.momentum.toFixed(1)} · Volume {row.scoreBreakdown.volume.toFixed(1)}</small></td>
                  <td className="num">{idr(row.close)}</td><td className="num">{idr(row.stop)}</td><td className="num">{idr(row.target)}</td>
                  <td>{row.trend === "above_ma50" ? <span className="pos">Di atas MA50</span> : row.trend === "below_ma50" ? <span className="neg">Di bawah MA50</span> : <span className="muted">Belum cukup</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {filtered.length > 0 && (
        <nav className="stock-pagination" aria-label="Navigasi halaman screener">
          <Link aria-disabled={page <= 1} className={`chip ${page <= 1 ? "disabled" : ""}`} href={href(params, Math.max(1, page - 1), selected)}>← Sebelumnya</Link>
          <span className="stock-pagination-current">Halaman <b>{page}</b> / {totalPages}</span>
          <Link aria-disabled={page >= totalPages} className={`chip ${page >= totalPages ? "disabled" : ""}`} href={href(params, Math.min(totalPages, page + 1), selected)}>Berikutnya →</Link>
        </nav>
      )}

      <p className="dashboard-disclaimer">Skor dan klasifikasi ini adalah alat penyaringan berbasis data historis, bukan rekomendasi beli/jual atau jaminan hasil. Zona SMC merupakan proxy rentang harga 60 sesi; konfirmasi order block, fair value gap, dan liquidity sweep belum diklaim oleh versi ini. Stop/target hanya tersedia bila Swing Setup menghasilkan level ATR.</p>
    </main>
  );
}
