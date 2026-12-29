import Link from "next/link";
import { getStockRows } from "@/lib/data";
import { idr, pct } from "@/lib/format";
import { phaseOf } from "@/lib/phases";

export const revalidate = 900;

type SearchParams = { q?: string; sector?: string; page?: string; size?: string };

function pageHref(page: number, q: string, sector: string, size: number) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (sector) params.set("sector", sector);
  if (size !== 25) params.set("size", String(size));
  if (page > 1) params.set("page", String(page));
  const query = params.toString();
  return query ? `/all?${query}` : "/all";
}

export default async function AllStocks({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  const q = (params.q ?? "").trim().slice(0, 60);
  const { rows } = await getStockRows();
  const sectors = Array.from(new Set(rows.map((r) => r.sector).filter((s): s is string => !!s))).sort();
  const sector = params.sector && sectors.includes(params.sector) ? params.sector : "";
  const requestedSize = Number(params.size);
  const pageSize = [25, 50, 100].includes(requestedSize) ? requestedSize : 25;
  const needle = q.toLocaleLowerCase("id-ID");

  const filtered = rows.filter((r) => {
    const matchesQuery = !needle || r.code.toLocaleLowerCase("id-ID").includes(needle)
      || r.name.toLocaleLowerCase("id-ID").includes(needle);
    return matchesQuery && (!sector || r.sector === sector);
  });

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const requestedPage = Number.parseInt(params.page ?? "1", 10);
  const page = Number.isFinite(requestedPage) ? Math.min(Math.max(requestedPage, 1), totalPages) : 1;
  const start = (page - 1) * pageSize;
  const list = filtered.slice(start, start + pageSize);
  const firstRow = filtered.length ? start + 1 : 0;
  const lastRow = Math.min(start + pageSize, filtered.length);

  return (
    <main>
      <p className="eyebrow">UNIVERSE SAHAM BEI</p>
      <h1>Semua saham</h1>
      <p className="muted lead">Cari saham berdasarkan kode atau nama, lalu buka detail untuk melihat riwayat harga dan analisis.</p>

      <form className="stock-browser-controls" action="/all" method="get">
        <label className="stock-search">
          <span>Cari saham</span>
          <input type="search" name="q" value={q} placeholder="Contoh: BBCA atau Bank Central Asia" maxLength={60} />
        </label>
        <label>
          <span>Sektor</span>
          <select name="sector" defaultValue={sector}>
            <option value="">Semua sektor</option>
            {sectors.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label>
          <span>Baris per halaman</span>
          <select name="size" defaultValue={String(pageSize)}>
            <option value="25">25 saham</option>
            <option value="50">50 saham</option>
            <option value="100">100 saham</option>
          </select>
        </label>
        <button type="submit" className="stock-search-submit">Terapkan</button>
        {(q || sector || pageSize !== 25) && <Link className="chip reset" href="/all">Reset</Link>}
      </form>

      <div className="stock-browser-summary">
        <p className="count">
          Menampilkan <b>{firstRow}–{lastRow}</b> dari <b>{filtered.length}</b> saham
          {q ? <> untuk pencarian <b>“{q}”</b></> : null}
          {sector ? <> pada sektor <b>{sector}</b></> : null}.
          <span className="muted"> Total master aktif: {rows.length} saham.</span>
        </p>
        <span className="muted stock-page-indicator">Halaman {page} dari {totalPages}</span>
      </div>

      {list.length === 0 ? (
        <div className="empty">
          <b>Saham tidak ditemukan.</b>
          <p>Coba kode atau nama lain, atau hapus filter sektor.</p>
          <Link href="/all">Tampilkan semua saham</Link>
        </div>
      ) : (
        <div className="scroll stock-table-wrap">
          <table>
            <thead><tr><th>Kode</th><th>Nama</th><th>Sektor</th><th>Fase</th><th className="num">Penutupan</th><th className="num">Hari ini</th></tr></thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.code}>
                  <td><Link href={`/stocks/${r.code}`}><b>{r.code}</b></Link></td>
                  <td>{r.name}</td>
                  <td>{r.sector ?? "–"}</td>
                  <td>{r.phase ? <><i className="dot" style={{ background: phaseOf(r.phase).color }} />{phaseOf(r.phase).label}</> : <span className="muted">Tanpa sinyal</span>}</td>
                  <td className="num">{idr(r.close)}</td>
                  <td className={`num ${(r.chg ?? 0) >= 0 ? "pos" : "neg"}`}>{pct(r.chg)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {filtered.length > 0 && (
        <nav className="stock-pagination" aria-label="Navigasi halaman saham">
          <Link aria-disabled={page <= 1} className={`chip ${page <= 1 ? "disabled" : ""}`} href={pageHref(Math.max(1, page - 1), q, sector, pageSize)}>← Sebelumnya</Link>
          <span className="stock-pagination-current">Halaman <b>{page}</b> / {totalPages}</span>
          <Link aria-disabled={page >= totalPages} className={`chip ${page >= totalPages ? "disabled" : ""}`} href={pageHref(Math.min(totalPages, page + 1), q, sector, pageSize)}>Berikutnya →</Link>
        </nav>
      )}
      <p className="dashboard-disclaimer">Catatan: daftar ini mencakup saham biasa yang tercatat di master. Saham tanpa candle pada tanggal screening tetap ada di master, tetapi tidak otomatis memenuhi syarat screening. Fase dan skor teknikal bukan rekomendasi investasi.</p>
    </main>
  );
}
