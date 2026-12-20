import { sql } from "./db";
import { CATEGORY_ORDER, detectAdmd, detectSwing, latestSignal, round1, sma } from "./combined-engine";
import type { Bar, CombinedCategory, CombinedResult, CombinedRow } from "./combined-engine";
export type { CombinedCategory } from "./combined-engine";

type DbBar = {
  stock_code: string;
  stock_name: string;
  as_of_date: string;
  sector: string | null;
  d: string;
  o: number;
  h: number;
  l: number;
  c: number;
  v: number;
};


export async function getCombinedRanking(): Promise<CombinedResult> {
  const records = await sql`
    WITH latest AS (
      SELECT MAX(d.trade_date) AS as_of_date
      FROM daily_ohlcv d
      JOIN stocks active ON active.stock_code = d.stock_code AND active.is_active = true
    ),
    ranked_bars AS (
      SELECT d.stock_code, s.stock_name, s.sector, to_char(latest.as_of_date, 'YYYY-MM-DD') AS as_of_date,
             to_char(d.trade_date, 'YYYY-MM-DD') AS d,
             d.open_price::float AS o, d.high_price::float AS h,
             d.low_price::float AS l, d.close_price::float AS c,
             d.volume::float AS v
      FROM daily_ohlcv d
      JOIN stocks s ON s.stock_code = d.stock_code AND s.is_active = true
      CROSS JOIN latest
      WHERE d.volume > 0
        AND d.open_price > 0 AND d.high_price > 0 AND d.low_price > 0 AND d.close_price > 0
        AND d.high_price >= d.low_price
        AND d.high_price >= GREATEST(d.open_price, d.close_price)
        AND d.low_price <= LEAST(d.open_price, d.close_price)
    )
    SELECT stock_code, stock_name, sector, as_of_date, d, o, h, l, c, v
    FROM ranked_bars
    -- Keep the full valid history so recursive EMA values match Python.
    ORDER BY stock_code, d
  ` as unknown as DbBar[];

  if (!records.length) return { asOfDate: null, loadedTickers: 0, eligibleTickers: 0, rows: [] };

  const grouped = new Map<string, { name: string; sector: string | null; bars: Bar[] }>();
  for (const row of records) {
    const group = grouped.get(row.stock_code) ?? { name: row.stock_name, sector: row.sector, bars: [] };
    group.bars.push({ d: row.d, o: Number(row.o), h: Number(row.h), l: Number(row.l), c: Number(row.c), v: Number(row.v) });
    grouped.set(row.stock_code, group);
  }
  const asOfDate = records[0].as_of_date;
  const eligible = [...grouped.entries()].filter(([, value]) => value.bars[value.bars.length - 1]?.d === asOfDate);
  const rows: CombinedRow[] = [];

  for (const [ticker, stock] of eligible) {
    const bars = stock.bars;
    const admd = detectAdmd(bars), swing = detectSwing(bars);
    const admdBull = latestSignal(admd.bullish, ["Mark Up", "Akumulasi"]);
    const admdBear = latestSignal(admd.bearish, []);
    const swingBull = latestSignal(swing.bullish, ["Swing_Confirmed_Bullish", "Swing_Early_Bullish", "MA_Golden_Cross", "MACD_Bullish_Cross"]);
    const swingBear = latestSignal(swing.bearish, []);
    if (!admdBull && !admdBear && !swingBull && !swingBear) continue;
    const trendMa = sma(bars.map((b) => b.c), 50).at(-1);
    const trend = typeof trendMa === "number" && Number.isFinite(trendMa) ? (bars[bars.length - 1].c > trendMa ? "above_ma50" : "below_ma50") : "unknown";
    const pointsAdmd = admdBull ? Math.max(0, Math.min(10, admdBull.strength)) / 10 * 35 : 0;
    const pointsSwing = swingBull ? Math.max(0, Math.min(10, swingBull.strength)) / 10 * 35 : 0;
    const pointsTrend = trend === "above_ma50" && (admdBull || swingBull) ? 30 : 0;
    const score = round1(pointsAdmd + pointsSwing + pointsTrend);
    const riskFlags: string[] = [];
    if (admdBear) riskFlags.push("ADMD_BEARISH");
    if (swingBear) riskFlags.push("SWING_BEARISH");
    if (trend === "below_ma50") riskFlags.push("BELOW_MA50");

    const hasBull = Boolean(admdBull || swingBull);
    let category: CombinedCategory;
    if (riskFlags.length && hasBull) category = "waspada";
    else if (admdBull?.signal === "Mark Up" && swingBull?.signal === "Swing_Confirmed_Bullish") category = "konfirmasi_kuat";
    else if (admdBull && swingBull) category = "konfirmasi_awal";
    else if (hasBull) category = "pantau";
    else category = "waspada";

    const reasons: string[] = [];
    if (admdBull) reasons.push(`ADMD ${admdBull.signal} (${admdBull.strength.toFixed(1)}/10)`);
    if (swingBull) reasons.push(`Swing ${swingBull.signal} (${swingBull.strength.toFixed(1)}/10)`);
    if (admdBear) reasons.push(`peringatan ADMD ${admdBear.signal}`);
    if (swingBear) reasons.push(`peringatan Swing ${swingBear.signal}`);
    if (trend !== "unknown") reasons.push(`close di ${trend === "above_ma50" ? "atas" : "bawah"} MA50`);
    if (!reasons.length) reasons.push("Tidak ada sinyal bullish terkonfirmasi");

    rows.push({
      ticker, name: stock.name, sector: stock.sector, rank: 0, category, score,
      admdSignal: admdBull?.signal ?? null, admdStrength: admdBull?.strength ?? null,
      swingSignal: swingBull?.signal ?? null, swingStrength: swingBull?.strength ?? null,
      close: bars[bars.length - 1].c, stop: swingBull?.stop ?? null, target: swingBull?.target ?? null,
      trend, riskFlags, reason: reasons.join("; "),
    });
  }

  rows.sort((a, b) => CATEGORY_ORDER[a.category] - CATEGORY_ORDER[b.category] || b.score - a.score || a.ticker.localeCompare(b.ticker));
  rows.forEach((row, index) => { row.rank = index + 1; });
  return { asOfDate, loadedTickers: grouped.size, eligibleTickers: eligible.length, rows };
}
