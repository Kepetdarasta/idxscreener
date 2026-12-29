import assert from "node:assert/strict";
import test from "node:test";
import {
  assessFreshnessRows,
  getIdxCalendarDayStatus,
  getJakartaDate,
  getLatestCompletedIdxTradingDate,
  isMarketDataStale,
} from "../lib/idx-freshness.ts";

const row = (overrides: Record<string, unknown> = {}) => ({
  code: "BBCA",
  name: "Bank Central Asia Tbk",
  latestDate: "2026-12-23",
  open: 9000,
  high: 9100,
  low: 8950,
  close: 9050,
  volume: 1000,
  ...overrides,
});

test("IDX calendar distinguishes 2027 exchange holiday and trading day", () => {
  assert.equal(getIdxCalendarDayStatus("2027-01-05").status, "EXCHANGE_HOLIDAY");
  assert.equal(getIdxCalendarDayStatus("2027-01-06").status, "TRADING_DAY");
});

test("calendar fails closed outside reviewed years", () => {
  assert.equal(getIdxCalendarDayStatus("2028-01-03").status, "UNSUPPORTED_CALENDAR");
  assert.throws(() => getIdxCalendarDayStatus("2027-02-30"), /Tanggal harus valid/);
});

test("latest completed session skips current day, holidays, and weekends in Jakarta", () => {
  // Sunday 27 Dec 2026: 24–25 Dec are exchange holidays, then weekend.
  const result = getLatestCompletedIdxTradingDate(new Date("2026-12-27T14:00:00.000Z"));
  assert.equal(result.expectedDate, "2026-12-23");
  assert.equal(result.status, "TRADING_DAY");
});

test("current trading date remains provisional until 20:00 WIB", () => {
  const beforeCutoff = getLatestCompletedIdxTradingDate(new Date("2026-12-29T11:59:00.000Z"));
  const afterCutoff = getLatestCompletedIdxTradingDate(new Date("2026-12-29T13:00:00.000Z"));
  assert.equal(beforeCutoff.expectedDate, "2026-12-28");
  assert.equal(afterCutoff.expectedDate, "2026-12-29");
  assert.equal(getJakartaDate(new Date("2026-12-29T04:00:00.000Z")), "2026-12-29");
});

test("year boundary uses the reviewed previous-year calendar", () => {
  const result = getLatestCompletedIdxTradingDate(new Date("2027-01-02T04:00:00.000Z"));
  assert.equal(result.expectedDate, "2026-12-30");
});

test("unsupported current calendar never guesses a weekday", () => {
  const result = getLatestCompletedIdxTradingDate(new Date("2028-01-04T04:00:00.000Z"));
  assert.equal(result.expectedDate, null);
  assert.equal(result.status, "UNSUPPORTED_CALENDAR");
});

test("freshness statuses cover all seven required states", () => {
  const result = assessFreshnessRows([
    row(),
    row({ code: "ZERO", volume: 0 }),
    row({ code: "MISSING", latestDate: "2026-12-22" }),
    row({ code: "NONE", latestDate: null }),
    row({ code: "INVALID", high: 8900 }),
    row({ code: "CURRENT", latestDate: "2026-12-24" }),
    row({ code: "FUTURE", latestDate: "2026-12-25" }),
  ], "2026-12-23", "2026-12-24");
  assert.deepEqual(result.map((item) => item.status), [
    "FRESH",
    "ZERO_VOLUME",
    "MISSING_EXPECTED_DATE",
    "NO_HISTORY",
    "INVALID_BAR",
    "CURRENT_SESSION_UNCONFIRMED",
    "FUTURE_DATA",
  ]);
});

test("rejects a weekend or exchange holiday as expected screening date", () => {
  assert.throws(() => assessFreshnessRows([row()], "2026-12-27"), /bukan hari perdagangan/);
  assert.throws(() => assessFreshnessRows([row()], "2026-12-24"), /bukan hari perdagangan/);
});

test("zero volume is not counted as fresh even when OHLC values are valid", () => {
  const [result] = assessFreshnessRows([row({ volume: 0 })], "2026-12-23");
  assert.equal(result.status, "ZERO_VOLUME");
});

test("invalid negative volume and invalid OHLC geometry fail closed", () => {
  const result = assessFreshnessRows([
    row({ code: "NEG", volume: -1 }),
    row({ code: "BAD", low: 9200 }),
  ], "2026-12-23");
  assert.deepEqual(result.map((item) => item.status), ["INVALID_BAR", "INVALID_BAR"]);
});

test("dashboard stale-data warning triggers for missing or behind data only", () => {
  assert.equal(isMarketDataStale("2026-12-18", "2026-12-23"), true);
  assert.equal(isMarketDataStale(null, "2026-12-23"), true);
  assert.equal(isMarketDataStale("2026-12-23", "2026-12-23"), false);
  assert.equal(isMarketDataStale("2026-12-23", null), false);
});
