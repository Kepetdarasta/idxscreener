import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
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

test("shared Python/TypeScript ADMD golden fixture", () => {
  const fixturePath = fileURLToPath(new URL("../../tests/fixtures/combined_admd_golden.json", import.meta.url));
  const fixture = JSON.parse(readFileSync(fixturePath, "utf8")) as {
    bars: Array<{ d: string; o: number; h: number; l: number; c: number; v: number }>;
    expected_admd: Record<string, number>;
    screening_date: string;
  };
  // Match the repository/SQL Policy A boundary: positive volume and valid candle geometry.
  const eligible = fixture.bars.filter((bar) =>
    bar.d <= fixture.screening_date &&
    bar.v > 0 && bar.o > 0 && bar.h > 0 && bar.l > 0 && bar.c > 0 &&
    bar.h >= bar.l && bar.h >= Math.max(bar.o, bar.c) && bar.l <= Math.min(bar.o, bar.c)
  );
  assert.equal(eligible.at(-1)?.d, fixture.screening_date);
  assert.equal(eligible.length, fixture.bars.length - 2);
  const result = detectAdmd(eligible);
  const actual = Object.fromEntries(
    [...result.bullish, ...result.bearish].map((signal) => [signal.signal, signal.strength])
  );
  assert.deepEqual(actual, fixture.expected_admd);
});
