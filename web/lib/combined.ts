import { sql } from "./db";
import { analyzeMarketContext, detectAdmd, detectSwing, sma, rankCombinedSignals } from "./combined-engine";
import type { Bar, CombinedCategory, CombinedContextInput, CombinedResult, CombinedRow, CombinedSignalInput, CombinedTrendInput } from "./combined-engine";
export type { CombinedCategory } from "./combined-engine";

type DbBar = {
  stock_code: string;
  stock_name: string;
  as_of_date: string;
  active_master: number;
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
      SELECT d.stock_code, s.stock_name, s.sector,
             (SELECT COUNT(*)::int FROM stocks WHERE is_active = true) AS active_master,
             to_char(latest.as_of_date, 'YYYY-MM-DD') AS as_of_date,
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
    SELECT stock_code, stock_name, sector, active_master, as_of_date, d, o, h, l, c, v
    FROM ranked_bars
    -- Keep the full valid history so recursive EMA values match Python.
    ORDER BY stock_code, d
  ` as unknown as DbBar[];

  if (!records.length) return { asOfDate: null, activeMasterTickers: 0, loadedTickers: 0, eligibleTickers: 0, rows: [] };

  const grouped = new Map<string, { name: string; sector: string | null; bars: Bar[] }>();
  for (const row of records) {
    const group = grouped.get(row.stock_code) ?? { name: row.stock_name, sector: row.sector, bars: [] };
    group.bars.push({ d: row.d, o: Number(row.o), h: Number(row.h), l: Number(row.l), c: Number(row.c), v: Number(row.v) });
    grouped.set(row.stock_code, group);
  }

  const asOfDate = records[0].as_of_date;
  const eligible = [...grouped.entries()].filter(([, value]) => value.bars[value.bars.length - 1]?.d === asOfDate);
  const admdInputs: CombinedSignalInput[] = [];
  const swingInputs: CombinedSignalInput[] = [];
  const trendInputs: CombinedTrendInput[] = [];
  const contextInputs: CombinedContextInput[] = [];

  for (const [ticker, stock] of eligible) {
    const bars = stock.bars;
    const admd = detectAdmd(bars);
    const swing = detectSwing(bars);
    for (const signal of [...admd.bullish, ...admd.bearish]) {
      admdInputs.push({ ticker, signal: signal.signal, strength: signal.strength, close: signal.close });
    }
    for (const signal of [...swing.bullish, ...swing.bearish]) {
      swingInputs.push({
        ticker, signal: signal.signal, strength: signal.strength, close: signal.close,
        stop_price: signal.stop ?? null, target_price: signal.target ?? null,
      });
    }
    const trendMa = sma(bars.map((bar) => bar.c), 50).at(-1);
    trendInputs.push({
      ticker,
      close: bars[bars.length - 1].c,
      ma50: typeof trendMa === "number" && Number.isFinite(trendMa) ? trendMa : null,
    });
    contextInputs.push({ ticker, ...analyzeMarketContext(bars) });
  }

  const ranked = rankCombinedSignals(admdInputs, swingInputs, trendInputs, contextInputs, eligible.map(([ticker]) => ticker));
  const rows: CombinedRow[] = ranked.map((row) => {
    const stock = grouped.get(row.ticker);
    if (!stock) throw new Error(`Combined ranking returned unknown ticker: ${row.ticker}`);
    return {
      ticker: row.ticker,
      name: stock.name,
      sector: stock.sector,
      rank: row.rank,
      category: row.category as CombinedCategory,
      score: row.score,
      admdSignal: row.admdSignal,
      admdStrength: row.admdStrength,
      admdStatus: row.admdStatus,
      swingSignal: row.swingSignal,
      swingStrength: row.swingStrength,
      close: row.close ?? stock.bars[stock.bars.length - 1].c,
      stop: row.stop,
      target: row.target,
      trend: row.trend,
      riskFlags: row.riskFlags,
      reason: row.reason,
      marketStructure: row.marketStructure,
      smcZone: row.smcZone,
      rangePosition: row.rangePosition,
      momentum20: row.momentum20,
      volumeRatio20: row.volumeRatio20,
      scoreBreakdown: row.scoreBreakdown,
    };
  });

  return { asOfDate, activeMasterTickers: Number(records[0].active_master), loadedTickers: grouped.size, eligibleTickers: eligible.length, rows };
}
