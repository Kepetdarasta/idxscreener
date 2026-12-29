import assert from "node:assert/strict";
import test from "node:test";

import {
  mapWithConcurrency,
  normalizeYahooChartPayload,
} from "../lib/yahoo-eod.ts";

function chartPayload(overrides: Record<string, unknown> = {}) {
  return {
    chart: {
      result: [{
        meta: { exchangeTimezoneName: "Asia/Jakarta" },
        timestamp: [
          Date.UTC(2026, 11, 28, 2) / 1000,
          Date.UTC(2026, 11, 29, 2) / 1000,
        ],
        indicators: {
          quote: [{
            open: [10, 11],
            high: [11, 12],
            low: [9, 10],
            close: [10.5, 11.5],
            volume: [100, 0],
          }],
        },
      }],
      ...overrides,
    },
  };
}

test("Yahoo volume is retained in shares and zero-volume candles are preserved", () => {
  const result = normalizeYahooChartPayload(chartPayload(), "BBCA", "2026-12-29");
  assert.equal(result.bars.length, 2);
  assert.equal(result.bars[0].tradeDate, "2026-12-28");
  assert.equal(result.bars[0].volume, 100);
  assert.equal(result.bars[1].volume, 0);
  assert.equal(result.invalidRows, 0);
});

test("Yahoo candle date is derived in Asia/Jakarta, not shifted to UTC day", () => {
  const result = normalizeYahooChartPayload(chartPayload(), "BBCA", "2026-12-28");
  assert.deepEqual(result.bars.map((bar) => bar.tradeDate), ["2026-12-28"]);
});

test("structurally invalid candles are skipped and counted", () => {
  const payload = chartPayload();
  payload.chart.result[0].indicators.quote[0].high[0] = 10;
  const result = normalizeYahooChartPayload(payload, "BBCA", "2026-12-29");
  assert.equal(result.bars.length, 1);
  assert.equal(result.invalidRows, 1);
});

test("duplicate candles for the same ticker and trade date are rejected", () => {
  const payload = chartPayload();
  payload.chart.result[0].timestamp[1] = payload.chart.result[0].timestamp[0];
  assert.throws(
    () => normalizeYahooChartPayload(payload, "BBCA", "2026-12-29"),
    /duplicate Yahoo candle/,
  );
});

test("concurrency helper preserves result order", async () => {
  const result = await mapWithConcurrency([3, 1, 2], 2, async (value) => value * 10);
  assert.deepEqual(result, [30, 10, 20]);
});
