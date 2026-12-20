// Pure, database-independent combined signal engine. Shared by dashboard and golden tests.
export type Bar = { d: string; o: number; h: number; l: number; c: number; v: number };
export type Signal = {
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
export const roundEven = (value: number, digits = 1) => {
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
export const round1 = (n: number) => roundEven(n, 1);
const mean = (values: number[]) => values.length ? values.reduce((a, b) => a + b, 0) / values.length : NaN;
const max = (values: number[]) => values.length ? Math.max(...values) : NaN;
const min = (values: number[]) => values.length ? Math.min(...values) : NaN;
export const sma = (values: number[], period: number): number[] =>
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
  // Match Python _cross_age: k=1 compares the previous bar with the latest bar.
  for (let k = 1; k <= window; k++) {
    if (hi[last - k] <= lo[last - k] && hi[last - k + 1] > lo[last - k + 1]) return k;
  }
  return null;
};
export const latestSignal = (signals: Signal[], preferred: string[]) => {
  if (!signals.length) return null;
  return [...signals].sort((a, b) => {
    const pa = preferred.indexOf(a.signal), pb = preferred.indexOf(b.signal);
    return (pa < 0 ? 99 : pa) - (pb < 0 ? 99 : pb) || b.strength - a.strength || a.signal.localeCompare(b.signal);
  })[0];
};

export function passesMarkupRiskFilter(bars: Bar[]): boolean {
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

export function detectAdmd(bars: Bar[]): { bullish: Signal[]; bearish: Signal[] } {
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

export function detectSwing(bars: Bar[]): { bullish: Signal[]; bearish: Signal[] } {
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

export const CATEGORY_ORDER: Record<CombinedCategory, number> = {
  konfirmasi_kuat: 0, konfirmasi_awal: 1, pantau: 2, waspada: 3,
};


export type CombinedSignalInput = {
  ticker: string; signal: string; strength?: number | null; close?: number | null;
  stop_price?: number | null; target_price?: number | null;
};
export type CombinedTrendInput = { ticker: string; close?: number | null; ma50?: number | null };

export function rankCombinedSignals(
  admdInput: CombinedSignalInput[], swingInput: CombinedSignalInput[], trendInput: CombinedTrendInput[] = [],
) {
  const bullishAdmd = new Set(["Akumulasi", "Mark Up"]);
  const bearishAdmd = new Set(["Distribusi", "Mark Down"]);
  const bullishSwing = new Set(["Swing_Confirmed_Bullish", "Swing_Early_Bullish", "MA_Golden_Cross", "MACD_Bullish_Cross"]);
  const bearishSwing = new Set(["Swing_Exit_Warning", "MA_Death_Cross", "MACD_Bearish_Cross"]);
  const bullPriority: Record<string, number> = {
    "Mark Up": 0, "Swing_Confirmed_Bullish": 0, "Swing_Early_Bullish": 1,
    "Akumulasi": 2, "MA_Golden_Cross": 3, "MACD_Bullish_Cross": 4,
  };
  const trendMap = new Map(trendInput.map((row) => [row.ticker.toUpperCase(), row]));
  const tickers = [...new Set([...admdInput, ...swingInput].map((row) => row.ticker.toUpperCase()))].sort();
  const best = (rows: CombinedSignalInput[], ticker: string, allowed: Set<string>, bullish: boolean) =>
    rows.filter((row) => row.ticker.toUpperCase() === ticker && allowed.has(row.signal))
      .sort((a, b) => (bullish ? (bullPriority[a.signal] ?? 99) - (bullPriority[b.signal] ?? 99) : 0)
        || (Number(b.strength ?? 0) - Number(a.strength ?? 0)) || a.signal.localeCompare(b.signal))[0] ?? null;
  const output = tickers.map((ticker) => {
    const aBull = best(admdInput, ticker, bullishAdmd, true);
    const aBear = best(admdInput, ticker, bearishAdmd, false);
    const sBull = best(swingInput, ticker, bullishSwing, true);
    const sBear = best(swingInput, ticker, bearishSwing, false);
    const trendRow = trendMap.get(ticker);
    let trend: CombinedCategory extends never ? never : "above_ma50" | "below_ma50" | "unknown" = "unknown";
    let pointsTrend = 0;
    if (trendRow && trendRow.close != null && trendRow.ma50 != null && Number.isFinite(trendRow.close) && Number.isFinite(trendRow.ma50) && trendRow.ma50 > 0) {
      trend = trendRow.close > trendRow.ma50 ? "above_ma50" : "below_ma50";
      if (trend === "above_ma50" && (aBull || sBull)) pointsTrend = 30;
    }
    const pointsA = aBull ? Math.max(0, Math.min(10, Number(aBull.strength ?? 0))) / 10 * 35 : 0;
    const pointsS = sBull ? Math.max(0, Math.min(10, Number(sBull.strength ?? 0))) / 10 * 35 : 0;
    const score = round1(pointsA + pointsS + pointsTrend);
    const riskFlags: string[] = [];
    if (aBear) riskFlags.push("ADMD_BEARISH");
    if (sBear) riskFlags.push("SWING_BEARISH");
    if (trend === "below_ma50") riskFlags.push("BELOW_MA50");
    const hasBull = Boolean(aBull || sBull);
    let category: CombinedCategory;
    if (riskFlags.length && hasBull) category = "waspada";
    else if (aBull?.signal === "Mark Up" && sBull?.signal === "Swing_Confirmed_Bullish") category = "konfirmasi_kuat";
    else if (aBull && sBull) category = "konfirmasi_awal";
    else if (hasBull) category = "pantau";
    else category = "waspada";
    const closeValue = trendRow?.close != null && Number.isFinite(trendRow.close)
      ? trendRow.close : (sBull?.close ?? aBull?.close ?? sBear?.close ?? aBear?.close ?? null);
    const reasons: string[] = [];
    if (aBull) reasons.push(`ADMD ${aBull.signal} (${Number(aBull.strength ?? 0).toFixed(1)}/10)`);
    if (sBull) reasons.push(`Swing ${sBull.signal} (${Number(sBull.strength ?? 0).toFixed(1)}/10)`);
    if (aBear) reasons.push(`peringatan ADMD ${aBear.signal}`);
    if (sBear) reasons.push(`peringatan Swing ${sBear.signal}`);
    if (trend !== "unknown") reasons.push(`close ${trend === "above_ma50" ? "di atas" : "di bawah"} MA50`);
    if (!reasons.length) reasons.push("Tidak ada sinyal bullish terkonfirmasi");
    return {
      ticker, rank: 0, category, score,
      admdSignal: aBull?.signal ?? null, admdStrength: aBull?.strength ?? null,
      swingSignal: sBull?.signal ?? null, swingStrength: sBull?.strength ?? null,
      close: closeValue, stop: sBull?.stop_price ?? null, target: sBull?.target_price ?? null,
      trend, riskFlags, reason: reasons.join("; "),
    };
  });
  const order: Record<CombinedCategory, number> = { konfirmasi_kuat: 0, konfirmasi_awal: 1, pantau: 2, waspada: 3 };
  output.sort((a,b) => order[a.category]-order[b.category] || b.score-a.score || a.ticker.localeCompare(b.ticker));
  output.forEach((row,index) => { row.rank=index+1; });
  return output;
}
