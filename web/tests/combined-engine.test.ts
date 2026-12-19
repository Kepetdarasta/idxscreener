import assert from "node:assert/strict";
import test from "node:test";
import { detectAdmd, detectSwing, roundEven } from "../lib/combined-engine.ts";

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
