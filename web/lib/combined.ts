import { sql } from "./db";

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

type Bar = { d: string; o: number; h: number; l: number; c: number; v: number };
type Signal = {
  signal: string;
  strength: number;
  close: number;
  stop?: number | null;
  target?: number | null;
};
export type CombinedCategory = "konfirmasi_kuat" | "konfirmasi_awal" | "pantau" | "waspada";
export type CombinedRow = {
  ticker: string;
  name: string;
  sector: string | null;
  rank: number;
  category: CombinedCategory;
  score: number;
  admdSignal: string | null;
  admdStrength: number | null;
  swingSignal: string | null;
  swingStrength: number | null;
  close: number;
  stop: number | null;
  target: number | null;
  trend: "above_ma50" | "below_ma50" | "unknown";
  riskFlags: string[];
  reason: string;
};
export type CombinedResult = {
  asOfDate: string | null;
  loadedTickers: number;
  eligibleTickers: number;
  rows: CombinedRow[];
};

// Match Python's round(value, digits): nearest value, ties to even.
const roundEven = (value: number, digits = 1) => {
  const factor = 10 ** digits;
  const scaled = value * factor;
  const lower = Math.floor(scaled);
  const fraction = scaled - lower;
  const isTie = Math.abs(fraction - 0.5) <= 1e-9;
  const rounded = isTie
    ? (lower % 2 === 0 ? lower : lower + 1)
    : Math.round(scaled);
  return rounded / factor;
};
const round1 = (n: number) => roundEven(n, 1);
const mean = (values: number[]) => values.length ? values.reduce((a, b) => a + b, 0) / values.length : NaN;
const max = (values: number[]) => values.length ? Math.max(...values) : NaN;
const min = (values: number[]) => values.length ? Math.min(...values) : NaN;
const sma = (values: number[], period: number): number[] =>
  values.map((_, i) => i + 1 < period ? NaN : mean(values.slice(i + 1 - period, i + 1)));
const ema = (values: number[], period: number): number[] => {
  const alpha = 2 / (period + 1);
  const out: number[] = [];
  values.forEach((value, i) => { out.push(i === 0 ? value : alpha * value + (1 - alpha) * out[i - 1]); });
  return out;
};
const pctChange = (values: number[], bars: number, i = values.length - 1) =>
  i < bars ? NaN : values[i] / values[i - bars] - 1;
const volumeRatio = (bars: Bar[], period: number, minPeriods = period): number[] =>
  bars.map((bar, i) => {
    const start = Math.max(0, i + 1 - period);
    const window = bars.slice(start, i + 1);
    return window.length < minPeriods ? NaN : bar.v / mean(window.map((x) => x.v));
  });
const obvSeries = (bars: Bar[]) => {
  let total = 0;
  return bars.map((bar, i) => {
    if (i > 0) total += Math.sign(bar.c - bars[i - 1].c) * bar.v;
    return total;
  });
};
const obvSlope = (values: number[], window: number) => {
  const y = values.slice(-window);
  if (y.length < window) return 0;
  const xm = (window - 1) / 2, ym = mean(y);
  let numerator = 0, denominator = 0;
  y.forEach((v, i) => { numerator += (i - xm) * (v - ym); denominator += (i - xm) ** 2; });
  return denominator ? numerator / denominator : 0;
};
const bollingerWidth = (closes: number[], period: number): number[] =>
  closes.map((_, i) => {
    if (i + 1 < period) return NaN;
    const w = closes.slice(i + 1 - period, i + 1), m = mean(w);
    const variance = w.reduce((sum, x) => sum + (x - m) ** 2, 0) / (period - 1);
    return m ? 4 * Math.sqrt(variance) / m : NaN;
  });
const atrSeries = (bars: Bar[], period: number): number[] => {
  const tr = bars.map((b, i) => i === 0 ? b.h - b.l : max([
    b.h - b.l, Math.abs(b.h - bars[i - 1].c), Math.abs(b.l - bars[i - 1].c),
  ]));
  return sma(tr, period);
};
const crossAge = (a: number[], b: number[], window: number, up: boolean): number | null => {
  if (a.length < window + 2) return null;
  const hi = up ? a : b, lo = up ? b : a, last = hi.length - 1;
  if (!(hi[last] > lo[last])) return null;
  for (let k = 1; k <= window; k++) {
    if (hi[last - k - 1] <= lo[last - k - 1] && hi[last - k] > lo[last - k]) return k;
  }
  return null;
};
const latestSignal = (signals: Signal[], preferred: string[]) => {
  if (!signals.length) return null;
  return [...signals].sort((a, b) => {
    const pa = preferred.indexOf(a.signal), pb = preferred.indexOf(b.signal);
    return (pa < 0 ? 99 : pa) - (pb < 0 ? 99 : pb) || b.strength - a.strength || a.signal.localeCompare(b.signal);
  })[0];
};

function passesMarkupRiskFilter(bars: Bar[]): boolean {
  // Match src/signals/risk_manager.py: Stage 3 rejects Mark Up below RR 1.2.
  const n = bars.length;
  const rangeWindow = bars.slice(-21, -1);
  if (rangeWindow.length < 20) return false;

  const rangeHigh = max(rangeWindow.map((bar) => bar.h));
  const rangeLow = min(rangeWindow.map((bar) => bar.l));
  const resistance = max(bars.slice(-6, -1).map((bar) => bar.h));
  const atr = atrSeries(bars, 14)[n - 1];
  if (![rangeHigh, rangeLow, resistance, atr].every(Number.isFinite) || atr <= 0 || rangeHigh <= rangeLow) return false;

  const close = bars[n - 1].c;
  const stop = Math.max(resistance - atr, rangeLow);
  const risk = close - stop;
  const reward = rangeHigh - rangeLow;
  if (risk <= 0) return false;
  return reward / risk >= 1.2;
}

function detectAdmd(bars: Bar[]): { bullish: Signal[]; bearish: Signal[] } {
  const bullish: Signal[] = [], bearish: Signal[] = [];
  const n = bars.length, closes = bars.map((b) => b.c), volumes = bars.map((b) => b.v);
  if (n < 35) return { bullish, bearish };

  // Accumulation: Bollinger width in the lowest 25% of the 30-session window + rising OBV.
  const widths = bollingerWidth(closes, 20), widthNow = widths[n - 1];
  const widthHistory = widths.slice(-30).filter(Number.isFinite);
  const percentile = widthHistory.length ? widthHistory.filter((x) => x < widthNow).length / widthHistory.length : NaN;
  const obv = obvSeries(bars), slope = obvSlope(obv, 10);
  const isAccumulating = Number.isFinite(widthNow) && Number.isFinite(percentile) && percentile <= 0.25 && slope > 0;
  const vr20 = volumeRatio(bars, 20)[n - 1];
  if (isAccumulating) {
    let strength = 6 + (1 - percentile) * 2;
    if (Number.isFinite(vr20) && vr20 < 1) strength += 1.5;
    bullish.push({ signal: "Akumulasi", strength: round1(Math.min(10, strength)), close: bars[n - 1].c });
  }

  // Mark Up: only after accumulation, with a five-session breakout and volume/OBV confirmation.
  if (isAccumulating && n >= 21) {
    const resistance = max(bars.slice(-6, -1).map((b) => b.h));
    const ratio = vr20;
    const obvNow = obv[n - 1], priorObvHigh = max(obv.slice(-6, -1));
    if (bars[n - 1].c > resistance && Number.isFinite(ratio) && ratio >= 1.5 && obvNow >= priorObvHigh && passesMarkupRiskFilter(bars)) {
      bullish.push({ signal: "Mark Up", strength: round1(Math.min(10, 7 + Math.min(2, ratio - 1.5))), close: bars[n - 1].c });
    }
  }

  // Distribution / Mark Down use the shared derived volume ratio (20 sessions, minimum 5).
  const vrDerived = volumeRatio(bars, 20, 5)[n - 1];
  const change5 = pctChange(closes, 5), change3 = pctChange(closes, 3), return1 = pctChange(closes, 1);
  if (n >= 6 && Number.isFinite(change5) && change5 >= -0.10 && change5 <= 0.02 && Number.isFinite(vrDerived) && vrDerived >= 1) {
    let strength = 0;
    if (change5 >= -0.01 && change5 <= 0.02) strength += 50;
    else if (change5 >= -0.10 && change5 < -0.01) strength += 35;
    if (vrDerived >= 1.5) strength += 30;
    else if (vrDerived >= 1) strength += 15;
    bearish.push({ signal: "Distribusi", strength: round1(Math.min(strength, 65) / 10), close: bars[n - 1].c });
  }
  if (n >= 5 && Number.isFinite(change3) && change3 <= -0.05 && Number.isFinite(vrDerived) && vrDerived >= 1.2) {
    let strength = Math.min(Math.abs(change3) / 0.05, 2) * 30;
    if (vrDerived >= 2) strength += 30;
    else if (vrDerived >= 1.2) strength += 20;
    if (Number.isFinite(return1) && return1 <= -0.02) strength += 10;
    bearish.push({ signal: "Mark Down", strength: round1(Math.min(strength, 100) / 10), close: bars[n - 1].c });
  }
  return { bullish, bearish };
}

function detectSwing(bars: Bar[]): { bullish: Signal[]; bearish: Signal[] } {
  const bullish: Signal[] = [], bearish: Signal[] = [];
  const n = bars.length;
  const closes = bars.map((b) => b.c);

  // Python ma_cross.detect requires 25 sessions; keep this independent
  // from Swing Setup's longer 58-session minimum.
  if (n >= 25) {
    const ma5 = sma(closes, 5), ma20 = sma(closes, 20);
    if (Number.isFinite(ma5[n - 2]) && Number.isFinite(ma20[n - 2]) &&
        Number.isFinite(ma5[n - 1]) && Number.isFinite(ma20[n - 1])) {
      const gap = ma20[n - 1] ? (ma5[n - 1] - ma20[n - 1]) / ma20[n - 1] : 0;
      if (ma5[n - 2] <= ma20[n - 2] && ma5[n - 1] > ma20[n - 1]) {
        bullish.push({ signal: "MA_Golden_Cross", strength: round1(Math.min(10, 5 + Math.min(Math.abs(gap) * 100, 5))), close: bars[n - 1].c });
      }
      if (ma5[n - 2] >= ma20[n - 2] && ma5[n - 1] < ma20[n - 1]) {
        bearish.push({ signal: "MA_Death_Cross", strength: round1(Math.min(10, 5 + Math.min(Math.abs(gap) * 100, 5))), close: bars[n - 1].c });
      }
    }
  }

  // Python macd_cross.detect requires 45 sessions (12,26,9 + 10 warm-up).
  if (n >= 45) {
    const fast = ema(closes, 12), slow = ema(closes, 26);
    const macd = fast.map((v, i) => v - slow[i]), signal = ema(macd, 9);
    const hist = macd[n - 1] - signal[n - 1];
    const close = closes[n - 1];
    const macdStrength = round1(Math.min(10, 5 + Math.min(Math.abs(hist) / close * 500, 5)));
    if (macd[n - 2] <= signal[n - 2] && macd[n - 1] > signal[n - 1]) {
      bullish.push({ signal: "MACD_Bullish_Cross", strength: macdStrength, close });
    }
    if (macd[n - 2] >= signal[n - 2] && macd[n - 1] < signal[n - 1]) {
      bearish.push({ signal: "MACD_Bearish_Cross", strength: macdStrength, close });
    }
  }

  // Python swing_setup.detect has its own stricter 58-session minimum.
  if (n < 58) return { bullish, bearish };

  const ma5 = sma(closes, 5), ma20 = sma(closes, 20), ma50 = sma(closes, 50);
  const fast = ema(closes, 12), slow = ema(closes, 26);
  const macd = fast.map((v, i) => v - slow[i]), signal = ema(macd, 9);
  const maUp = crossAge(ma5, ma20, 3, true), macdUp = crossAge(macd, signal, 3, true);
  const maDown = crossAge(ma5, ma20, 3, false), macdDown = crossAge(macd, signal, 3, false);
  const vr = volumeRatio(bars, 20), volPeak = max(vr.slice(-3).filter(Number.isFinite));
  const volumeOk = Number.isFinite(volPeak) && volPeak >= 1.2;
  const close = closes[n - 1], trend = ma50[n - 1];

  if (maDown !== null || macdDown !== null) {
    let score = maDown !== null && macdDown !== null ? 7 : 5;
    if (close < trend) score += 1;
    if (volumeOk) score += 1;
    bearish.push({ signal: "Swing_Exit_Warning", strength: round1(Math.min(10, score)), close });
  } else if (maUp !== null || macdUp !== null) {
    if (close > trend) {
      const gap = (ma5[n - 1] - ma20[n - 1]) / ma20[n - 1];
      if (maUp === null || gap >= 0.002) {
        const atr = atrSeries(bars, 14)[n - 1];
        if (Number.isFinite(atr) && atr > 0) {
          const stop = close - 2 * atr;
          if (stop > 0) {
            const target = close + 2 * (close - stop);
            const both = maUp !== null && macdUp !== null;
            let score = both ? 6 : 4;
            if (macd[n - 1] > 0) score += 1;
            if (volumeOk) score += 1;
            if (ma50[n - 1] > ma50[n - 6]) score += 1;
            if (maUp !== null && gap >= 0.01) score += 1;
            bullish.push({
              signal: both ? "Swing_Confirmed_Bullish" : "Swing_Early_Bullish",
              strength: round1(Math.min(10, score)), close,
              stop: roundEven(stop, 2),
              target: roundEven(target, 2),
            });
          }
        }
      }
    }
  }
  return { bullish, bearish };
}

const CATEGORY_ORDER: Record<CombinedCategory, number> = {
  konfirmasi_kuat: 0, konfirmasi_awal: 1, pantau: 2, waspada: 3,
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
             d.volume::float AS v,
             ROW_NUMBER() OVER (PARTITION BY d.stock_code ORDER BY d.trade_date DESC) AS rn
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
    WHERE rn <= 100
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
