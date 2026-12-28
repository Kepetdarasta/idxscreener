import ScreenerClient from "@/components/ScreenerClient";
import { getStockRows } from "@/lib/data";

export const revalidate = 900;

export default async function SiklusADMD() {
  const { rows, screenDate } = await getStockRows();
  return (
    <main className="wide">
      <h1>Siklus ADMD</h1>
      <p className="muted lead">Fase akumulasi, mark up, distribusi, dan mark down dari pola harga dan volume. Hanya saham yang sinyalnya terdeteksi pada penutupan terakhir. Fase menggambarkan pola harga dan volume, bukan ramalan arah harga.</p>
      <ScreenerClient rows={rows.filter((r) => r.phase)} date={screenDate} />
    </main>
  );
}
