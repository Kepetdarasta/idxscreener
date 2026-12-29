/**
 * Read-only IDX freshness assessment for the web Data Health page.
 *
 * Calendar coverage is deliberately limited to the reviewed 2026–2027
 * exchange calendars. Before 20:00 WIB the expected date is the prior
 * completed session; after the daily ETL window, today's session may be
 * assessed. Current-day candles remain provisional until that cutoff.
 */
export type CalendarStatus = "TRADING_DAY" | "EXCHANGE_HOLIDAY" | "WEEKEND" | "UNSUPPORTED_CALENDAR";
export type FreshnessStatus =
  | "FRESH"
  | "ZERO_VOLUME"
  | "MISSING_EXPECTED_DATE"
  | "NO_HISTORY"
  | "INVALID_BAR"
  | "CURRENT_SESSION_UNCONFIRMED"
  | "FUTURE_DATA";

export type FreshnessInput = {
  code: string;
  name: string;
  latestDate: string | null;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
};

export type FreshnessAssessment = FreshnessInput & { status: FreshnessStatus };

const CALENDAR_SOURCES: Record<number, { announcement: string; url: string; publishedTradingDays: number }> = {
  2026: {
    announcement: "Peng-00171/BEI.POP/09-2025",
    url: "https://www.idxcarbon.co.id/document/share/158/0a901391-a0ad-4ca5-930e-2788cb7eb27f",
    publishedTradingDays: 239,
  },
  2027: {
    announcement: "Peng-00169/BEI.POP/09-2026 (koreksi Peng-00171/BEI.POP/09-2026)",
    url: "https://www.idxchannel.com/market-news/dear-investor-ini-kalender-libur-bursa-efek-indonesia-2027",
    publishedTradingDays: 241,
  },
};

const HOLIDAYS: Record<number, Record<string, string>> = {
  2026: {
    "2026-01-01": "Tahun Baru 2026 Masehi",
    "2026-01-16": "Isra Mikraj Nabi Muhammad SAW",
    "2026-02-16": "Cuti Bersama Tahun Baru Imlek 2577 Kongzili",
    "2026-02-17": "Tahun Baru Imlek 2577 Kongzili",
    "2026-03-18": "Cuti Bersama Hari Suci Nyepi Tahun Baru Saka 1948",
    "2026-03-19": "Hari Suci Nyepi Tahun Baru Saka 1948",
    "2026-03-20": "Cuti Bersama Idul Fitri 1447 Hijriah",
    "2026-03-23": "Cuti Bersama Idul Fitri 1447 Hijriah",
    "2026-03-24": "Cuti Bersama Idul Fitri 1447 Hijriah",
    "2026-04-03": "Wafat Yesus Kristus",
    "2026-05-01": "Hari Buruh Internasional",
    "2026-05-14": "Kenaikan Yesus Kristus",
    "2026-05-15": "Cuti Bersama Kenaikan Yesus Kristus",
    "2026-05-27": "Idul Adha 1447 Hijriah",
    "2026-05-28": "Cuti Bersama Idul Adha 1447 Hijriah",
    "2026-06-01": "Hari Lahir Pancasila",
    "2026-06-16": "1 Muharam Tahun Baru Islam 1448 Hijriah",
    "2026-08-17": "Proklamasi Kemerdekaan",
    "2026-08-25": "Maulid Nabi Muhammad SAW",
    "2026-12-24": "Cuti Bersama Kelahiran Yesus Kristus",
    "2026-12-25": "Kelahiran Yesus Kristus",
    "2026-12-31": "Libur Bursa akhir tahun",
  },
  2027: {
    "2027-01-01": "Tahun Baru 2027 Masehi",
    "2027-01-05": "Isra Mikraj Nabi Muhammad SAW 1448 Hijriah",
    "2027-02-05": "Cuti Bersama Tahun Baru Imlek 2578 Kongzili",
    "2027-03-08": "Hari Suci Nyepi Tahun Baru Saka 1949",
    "2027-03-09": "Cuti Bersama Idul Fitri 1448 Hijriah",
    "2027-03-10": "Idul Fitri 1448 Hijriah",
    "2027-03-11": "Idul Fitri 1448 Hijriah",
    "2027-03-12": "Cuti Bersama Idul Fitri 1448 Hijriah",
    "2027-03-15": "Cuti Bersama Idul Fitri 1448 Hijriah",
    "2027-03-25": "Cuti Bersama Wafat Yesus Kristus",
    "2027-03-26": "Wafat Yesus Kristus",
    "2027-05-06": "Kenaikan Yesus Kristus",
    "2027-05-17": "Idul Adha 1448 Hijriah",
    "2027-05-18": "Cuti Bersama Idul Adha 1448 Hijriah",
    "2027-05-19": "Cuti Bersama Hari Raya Waisak 2571 BE",
    "2027-05-20": "Hari Raya Waisak 2571 BE",
    "2027-06-01": "Hari Lahir Pancasila",
    "2027-08-17": "Proklamasi Kemerdekaan",
    "2027-12-24": "Cuti Bersama Kelahiran Yesus Kristus",
    "2027-12-31": "Libur Bursa akhir tahun",
  },
};

function isoDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

export function getJakartaDate(now: Date): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Jakarta",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const part = (type: string) => parts.find((item) => item.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

export function getIdxCalendarDayStatus(value: string): {
  date: string;
  status: CalendarStatus;
  isTradingDay: boolean | null;
  reason: string;
  announcement: string | null;
  sourceUrl: string | null;
} {
  const parsed = new Date(`${value}T00:00:00.000Z`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || Number.isNaN(parsed.getTime()) || isoDate(parsed) !== value) {
    throw new Error("Tanggal harus valid dan menggunakan format YYYY-MM-DD.");
  }
  const year = parsed.getUTCFullYear();
  const source = CALENDAR_SOURCES[year];
  if (!source) {
    return {
      date: value,
      status: "UNSUPPORTED_CALENDAR",
      isTradingDay: null,
      reason: `Kalender BEI tahun ${year} belum ditinjau.`,
      announcement: null,
      sourceUrl: null,
    };
  }
  const weekday = parsed.getUTCDay();
  if (weekday === 0 || weekday === 6) {
    return {
      date: value, status: "WEEKEND", isTradingDay: false,
      reason: "Akhir pekan.", announcement: source.announcement, sourceUrl: source.url,
    };
  }
  const holiday = HOLIDAYS[year][value];
  if (holiday) {
    return {
      date: value, status: "EXCHANGE_HOLIDAY", isTradingDay: false,
      reason: holiday, announcement: source.announcement, sourceUrl: source.url,
    };
  }
  return {
    date: value, status: "TRADING_DAY", isTradingDay: true,
    reason: "Hari kerja yang tidak tercantum sebagai libur pada kalender yang ditinjau.",
    announcement: source.announcement, sourceUrl: source.url,
  };
}

export function getLatestCompletedIdxTradingDate(now: Date): {
  expectedDate: string | null;
  status: CalendarStatus;
  reason: string;
  announcement: string | null;
  sourceUrl: string | null;
} {
  const today = getJakartaDate(now);
  const todayDate = new Date(`${today}T00:00:00.000Z`);
  const todayStatus = getIdxCalendarDayStatus(today);
  const timeParts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Jakarta",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(now);
  const hour = Number(timeParts.find((part) => part.type === "hour")?.value ?? "0");
  const minute = Number(timeParts.find((part) => part.type === "minute")?.value ?? "0");
  // After 20:00 WIB, allow the current trading date to become the expected EOD
  // session. This gives the 18:00 WIB ETL time to finish before judging freshness.
  if (todayStatus.isTradingDay && hour * 60 + minute >= 20 * 60) {
    return {
      expectedDate: today,
      status: todayStatus.status,
      reason: "Sesi perdagangan hari ini telah melewati batas pemeriksaan EOD 20:00 WIB.",
      announcement: todayStatus.announcement,
      sourceUrl: todayStatus.sourceUrl,
    };
  }
  // Before the EOD cutoff, use the previous completed session; today's bar is provisional.
  for (let offset = 1; offset <= 370; offset += 1) {
    const candidate = new Date(todayDate.getTime() - offset * 86_400_000);
    const date = isoDate(candidate);
    const result = getIdxCalendarDayStatus(date);
    if (result.status === "UNSUPPORTED_CALENDAR") {
      return {
        expectedDate: null, status: result.status, reason: result.reason,
        announcement: null, sourceUrl: null,
      };
    }
    if (result.isTradingDay) {
      return {
        expectedDate: date, status: result.status, reason: result.reason,
        announcement: result.announcement, sourceUrl: result.sourceUrl,
      };
    }
  }
  return {
    expectedDate: null, status: "UNSUPPORTED_CALENDAR",
    reason: "Tidak ditemukan sesi perdagangan dalam cakupan kalender yang ditinjau.",
    announcement: null, sourceUrl: null,
  };
}

function validOhlc(row: FreshnessInput): boolean {
  const values = [row.open, row.high, row.low, row.close];
  if (values.some((value) => value === null || !Number.isFinite(value) || value <= 0)) return false;
  const open = row.open as number;
  const high = row.high as number;
  const low = row.low as number;
  const close = row.close as number;
  return high >= low && high >= Math.max(open, close) && low <= Math.min(open, close);
}

/** True when the stored candle date is absent or behind the last completed IDX session. */
export function isMarketDataStale(latestCandleDate: string | null, expectedSessionDate: string | null): boolean {
  return expectedSessionDate !== null && latestCandleDate !== expectedSessionDate;
}

export function assessFreshnessRows(
  rows: FreshnessInput[],
  expectedDate: string,
  currentDate: string = expectedDate,
): FreshnessAssessment[] {
  const expected = getIdxCalendarDayStatus(expectedDate);
  if (!expected.isTradingDay) {
    throw new Error(`Tanggal target bukan hari perdagangan BEI yang disetujui: ${expected.status}.`);
  }
  return rows.map((row) => {
    let status: FreshnessStatus;
    if (!row.latestDate) status = "NO_HISTORY";
    else if (row.latestDate > expectedDate && row.latestDate === currentDate) status = "CURRENT_SESSION_UNCONFIRMED";
    else if (row.latestDate > expectedDate) status = "FUTURE_DATA";
    else if (row.latestDate < expectedDate) status = "MISSING_EXPECTED_DATE";
    else if (
      row.volume === null || !Number.isFinite(row.volume) || row.volume < 0 ||
      !validOhlc(row)
    ) status = "INVALID_BAR";
    else if (row.volume === 0) status = "ZERO_VOLUME";
    else status = "FRESH";
    return { ...row, status };
  });
}
