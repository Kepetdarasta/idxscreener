import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { analyzeMarketContext, detectAdmd, detectSwing, roundEven, rankCombinedSignals } from "../lib/combined-engine.ts";
import type { Bar } from "../lib/combined-engine.ts";

function bars(count: number) {
  return Array.from({ length: count }, (_, i) => ({
    d: `2026-01-${String(i + 1).padStart(2, "0")}`,
    o: 100, h: 101, l: 99, c: 100, v: 1000,
  }));
}

test("Python-compatible half-even rounding", () => {
  assert.equal(roundEven(2.25, 1), 2.2);
  assert.equal(roundEven(2.35, 1), 2.4);
  assert.equal(roundEven(2.5, 0), 2);
  assert.equal(roundEven(3.5, 0), 4);
});

test("ADMD does not evaluate fewer than 35 sessions", () => {
  const result = detectAdmd(bars(34));
  assert.deepEqual(result, { bullish: [], bearish: [] });
});

test("flat 35-session history is evaluated without manufacturing bullish signals", () => {
  const result = detectAdmd(bars(35));
  assert.deepEqual(result.bullish, []);
});

test("MA cross detector safely handles the 24/25-session boundary", () => {
  assert.deepEqual(detectSwing(bars(24)), { bullish: [], bearish: [] });
  assert.deepEqual(detectSwing(bars(25)), { bullish: [], bearish: [] });
});

test("MACD and Swing Setup history boundaries do not emit signals on flat prices", () => {
  assert.deepEqual(detectSwing(bars(44)), { bullish: [], bearish: [] });
  assert.deepEqual(detectSwing(bars(45)), { bullish: [], bearish: [] });
  assert.deepEqual(detectSwing(bars(57)), { bullish: [], bearish: [] });
  assert.deepEqual(detectSwing(bars(58)), { bullish: [], bearish: [] });
});

test("zero-volume and malformed rows remain outside the engine contract", () => {
  // Eligibility and candle geometry are enforced by the shared OHLCV repository/query,
  // before these pure detector functions receive their input.
  const valid = bars(58);
  assert.equal(valid.every((bar) => bar.v > 0 && bar.h >= bar.l), true);
  assert.deepEqual(detectSwing(valid), { bullish: [], bearish: [] });
});

function loadSharedFixture(fileName = "combined_admd_golden.json") {
  const fixturePath = fileURLToPath(new URL(`../../tests/fixtures/${fileName}`, import.meta.url));
  const fixture = JSON.parse(readFileSync(fixturePath, "utf8")) as {
    bars: Array<{ date: string; open: number; high: number; low: number; close: number; volume: number }>;
    expected_admd: Record<string, number>;
    expected_swing: { signal: string; strength: number; stop_price: number | null; target_price: number | null };
    screening_date: string;
  };
  const eligible = fixture.bars
    .filter((bar) =>
      bar.date <= fixture.screening_date &&
      bar.volume > 0 && bar.open > 0 && bar.high > 0 && bar.low > 0 && bar.close > 0 &&
      bar.high >= bar.low && bar.high >= Math.max(bar.open, bar.close) && bar.low <= Math.min(bar.open, bar.close)
    )
    .map((bar) => ({
      d: bar.date, o: bar.open, h: bar.high, l: bar.low, c: bar.close, v: bar.volume,
    }));
  assert.equal(eligible.at(-1)?.d, fixture.screening_date);
  assert.ok(eligible.length >= 58);
  return { fixture, eligible };
}

test("shared Python/TypeScript ADMD golden fixture", () => {
  const { fixture, eligible } = loadSharedFixture();
  const result = detectAdmd(eligible);
  const actual = Object.fromEntries(
    [...result.bullish, ...result.bearish].map((signal) => [signal.signal, signal.strength])
  );
  assert.deepEqual(actual, fixture.expected_admd);
});

test("shared Python/TypeScript bullish Swing golden fixture includes ATR stop and 2R target", () => {
  const { fixture, eligible } = loadSharedFixture("combined_swing_bullish_golden.json");
  const result = detectSwing(eligible);
  const actual = [...result.bullish, ...result.bearish].find((signal) => signal.signal === fixture.expected_swing.signal);
  assert.ok(actual, "expected bullish Swing Setup signal from shared fixture");
  assert.equal(actual.signal, fixture.expected_swing.signal);
  assert.equal(actual.strength, fixture.expected_swing.strength);
  assert.equal(actual.stop, fixture.expected_swing.stop_price);
  assert.equal(actual.target, fixture.expected_swing.target_price);
});

test("shared Python/TypeScript Swing exit golden fixture", () => {
  const { fixture, eligible } = loadSharedFixture();
  const result = detectSwing(eligible);
  const actual = [...result.bullish, ...result.bearish].find((signal) => signal.signal === "Swing_Exit_Warning");
  assert.ok(actual, "expected Swing_Exit_Warning from shared fixture");
  assert.equal(actual.signal, fixture.expected_swing.signal);
  assert.equal(actual.strength, fixture.expected_swing.strength);
  assert.equal(actual.stop ?? null, fixture.expected_swing.stop_price);
  assert.equal(actual.target ?? null, fixture.expected_swing.target_price);
});

test("shared Python/TypeScript combined ranking golden fixture", () => {
  const fixturePath = fileURLToPath(new URL("../../tests/fixtures/combined_ranking_golden.json", import.meta.url));
  const fixture = JSON.parse(readFileSync(fixturePath, "utf8"));
  const rows = rankCombinedSignals(fixture.admd, fixture.swing, fixture.trend);
  const actual = rows.map((row) => ({
    ticker: row.ticker, rank: row.rank, category: row.category, score: row.score,
    admd_signal: row.admdSignal, admd_strength: row.admdStrength,
    swing_signal: row.swingSignal, swing_strength: row.swingStrength,
    close: row.close, stop_price: row.stop, target_price: row.target,
    trend_status: row.trend, risk_flags: row.riskFlags,
  }));
  assert.deepEqual(actual, fixture.expected);
});


test("market context identifies bullish structure, SMC range position, momentum and volume expansion", () => {
  const rising: Bar[] = Array.from({ length: 80 }, (_, i) => {
    const base = 100 + i * 0.5 + Math.sin(i * 0.7) * 5;
    return { d: `2026-01-${String(i + 1).padStart(2, "0")}`, o: base - 0.2, h: base + 1, l: base - 1, c: base, v: i === 79 ? 2500 : 1000 };
  });
  const result = analyzeMarketContext(rising);
  assert.equal(result.marketStructure, "bullish");
  assert.ok(typeof result.momentum20 === "number" && result.momentum20 > 0);
  assert.ok(typeof result.momentum60 === "number" && result.momentum60 > 0);
  assert.ok(typeof result.volumeRatio20 === "number" && result.volumeRatio20 > 2);
  assert.ok(typeof result.rangePosition === "number" && result.rangePosition >= 0 && result.rangePosition <= 1);
  assert.notEqual(result.smcZone, "insufficient");
});

test("hybrid ranker includes eligible tickers with no detected signals", () => {
  const trend = [{ ticker: "NEUTRAL", close: 100, ma50: 90 }];
  const context = [{
    ticker: "NEUTRAL", marketStructure: "range" as const, smcZone: "equilibrium" as const,
    momentum20: 0, momentum60: 0, volumeRatio20: 1, ma50Rising: false,
  }];
  const rows = rankCombinedSignals([], [], trend, context, ["NEUTRAL"]);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].ticker, "NEUTRAL");
  assert.equal(rows[0].category, "waspada");
  assert.equal(rows[0].score, 34);
});

test("hybrid score breakdown never exceeds 100 points", () => {
  const trend = [{ ticker: "MAX", close: 100, ma50: 90 }];
  const context = [{
    ticker: "MAX", marketStructure: "bullish" as const, smcZone: "discount" as const,
    momentum20: 10, momentum60: 10, volumeRatio20: 2, ma50Rising: true,
  }];
  const admd = [{ ticker: "MAX", signal: "Mark Up", strength: 10, close: 100 }];
  const swing = [{ ticker: "MAX", signal: "Swing_Confirmed_Bullish", strength: 10, close: 100 }];
  const row = rankCombinedSignals(admd, swing, trend, context)[0];
  assert.equal(row.score, 100);
  assert.equal(Object.values(row.scoreBreakdown).reduce((sum, value) => sum + value, 0), 100);
});
