import Link from "next/link";
import { getCombinedRanking, CombinedCategory } from "@/lib/combined";
import { idr } from "@/lib/format";

export const revalidate = 900;

const CATEGORIES: Record<CombinedCategory, { label: string; description: string }> = {
  konfirmasi_kuat: {
    label: "Konfirmasi kuat",
    description: "ADMD Mark Up dan Swing bullish terkonfirmasi, tanpa tanda risiko yang terdeteksi.",
  },
  konfirmasi_awal: {
    label: "Konfirmasi awal",
    description: "ADMD dan Swing sama-sama bullish, tetapi belum keduanya mencapai konfirmasi penuh.",
  },
  pantau: {
    label: "Pantau",
    description: "Hanya satu dari dua sistem yang memberikan sinyal bullish.",
  },
  waspada: {
    label: "Waspada",
    description: "Ada sinyal bearish, harga di bawah MA50, atau belum ada sinyal bullish.",
  },
};
const ORDER: CombinedCategory[] = ["konfirmasi_kuat", "konfirmasi_awal", "pantau", "waspada"];
const tagClass: Record<CombinedCategory, string> = {
  konfirmasi_kuat: "tag ok",
  konfirmasi_awal: "tag",
  pantau: "tag",
  waspada: "tag warn",
};
const signalLabel = (signal: string | null) => {
  if (!signal) return "–";
  return signal.replaceAll("_", " ");
};

export default async function Kombinasi({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  const [{ view }, result] = await Promise.all([searchParams, getCombinedRanking()]);
  const selected = view && ORDER.includes(view as CombinedCategory) ? view as CombinedCategory : null;
  const counts = Object.fromEntries(ORDER.map((category) => [
    category, result.rows.filter((row) => row.category === category).length,
  ])) as Record<CombinedCategory, number>;
  const rows = result.rows.filter((row) => !selected || row.category === selected);

  return (
    <main className="wide">
      <h1>Kombinasi ADMD + Swing</h1>
      <p className="muted lead">
        Ranking dihitung langsung dari OHLCV Neon dengan aturan detektor ADMD dan Swing yang sama dengan engine Python.
        {result.asOfDate ? ` · tanggal screening ${result.asOfDate}` : ""}
      </p>

      <div className="rule">
        <p><b>Sumber:</b> <code>daily_ohlcv</code> Neon · <b>Data aktif:</b> {result.eligibleTickers} dari {result.loadedTickers} saham dengan candle positif pada tanggal screening.</p>
        <p><b>Policy A:</b> candle volume nol tetap tersimpan, tetapi tidak dihitung sebagai sesi indikator. Saham tanpa candle positif tepat pada tanggal screening tidak masuk ranking.</p>
        <p><b>Skor:</b> ADMD maksimal 35 poin, Swing maksimal 35 poin, dan konfirmasi MA50 maksimal 30 poin. Skor adalah prioritas heuristik, bukan probabilitas keuntungan atau jaminan return.</p>
      </div>

      <div className="cards">
        <Link href="/kombinasi" className={`card ${!selected ? "on" : ""}`}>
          <small>Semua hasil</small><b>{result.rows.length}</b>
        </Link>
        {ORDER.map((category) => (
          <Link key={category} href={`/kombinasi?view=${category}`} className={`card ${selected === category ? "on" : ""}`}>
            <small>{CATEGORIES[category].label}</small>
            <b className={category === "waspada" && counts[category] ? "warn" : ""}>{counts[category]}</b>
          </Link>
        ))}
      </div>

      {selected && <p className="muted">{CATEGORIES[selected].description}</p>}

      {rows.length === 0 ? (
        <p className="empty">{result.asOfDate ? "Belum ada saham yang menghasilkan sinyal untuk kategori ini." : "Data OHLCV belum tersedia di Neon."}</p>
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th className="num">Rank</th><th>Kategori</th><th>Saham</th><th>ADMD</th><th>Swing</th>
                <th className="num">Skor</th><th className="num">Harga</th><th className="num">Stop</th>
                <th className="num">Target</th><th>Tren MA50</th><th>Alasan / risiko</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.ticker}>
                  <td className="num">{row.rank}</td>
                  <td><span className={tagClass[row.category]}>{CATEGORIES[row.category].label}</span></td>
                  <td>
                    <Link href={`/stocks/${row.ticker}`}><b>{row.ticker}</b></Link>
                    <small className="muted">{row.name}</small>
                  </td>
                  <td>{row.admdSignal ? <>{signalLabel(row.admdSignal)}<small className="muted">{row.admdStrength?.toFixed(1)}/10</small></> : <span className="muted">–</span>}</td>
                  <td>{row.swingSignal ? <>{signalLabel(row.swingSignal)}<small className="muted">{row.swingStrength?.toFixed(1)}/10</small></> : <span className="muted">–</span>}</td>
                  <td className="num"><b>{row.score.toFixed(1)}</b></td>
                  <td className="num">{idr(row.close)}</td>
                  <td className="num">{idr(row.stop)}</td>
                  <td className="num">{idr(row.target)}</td>
                  <td>{row.trend === "above_ma50" ? <span className="pos">Di atas</span> : row.trend === "below_ma50" ? <span className="neg">Di bawah</span> : <span className="muted">Belum cukup data</span>}</td>
                  <td className="note">
                    {row.reason}
                    {row.riskFlags.length > 0 && <small className="neg">Risiko: {row.riskFlags.join(", ")}</small>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="muted fine">
        Ranking ini dihitung dari maksimal 100 sesi positif-volume terakhir per saham dan hanya memakai saham yang memiliki candle positif tepat pada tanggal screening. Stop dan target hanya ditampilkan jika setup Swing bullish menghasilkan level ATR. Hasil historis dan skor teknikal bukan rekomendasi beli/jual.
      </p>
    </main>
  );
}
