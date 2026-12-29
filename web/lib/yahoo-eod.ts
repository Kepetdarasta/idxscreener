export type YahooBar = {
  stockCode: string;
  tradeDate: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type YahooNormalization = {
  bars: YahooBar[];
  invalidRows: number;
};

type YahooQuote = {
  open?: Array<number | null>;
  high?: Array<number | null>;
  low?: Array<number | null>;
  close?: Array<number | null>;
  volume?: Array<number | null>;
};

type YahooChartPayload = {
  chart?: {
    error?: { code?: string; description?: string } | null;
    result?: Array<{
      meta?: { exchangeTimezoneName?: string };
      timestamp?: number[];
      indicators?: { quote?: YahooQuote[] };
    }> | null;
  };
};

function dateInTimezone(timestamp: number, timeZone: string): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date(timestamp * 1000));
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}`;
}

export function normalizeYahooChartPayload(
  payload: YahooChartPayload,
  stockCode: string,
  asOfDate: string,
): YahooNormalization {
  const chart = payload.chart;
  const error = chart?.error;
  if (error) {
    const description = error.description ?? "Yahoo chart provider error";
    if (/no data found|not found/i.test(description)) {
      return { bars: [], invalidRows: 0 };
    }
    throw new Error(`${stockCode}: ${description}`);
  }

  const result = chart?.result?.[0];
  if (!result) return { bars: [], invalidRows: 0 };

  const timestamps = result.timestamp ?? [];
  const quote = result.indicators?.quote?.[0];
  if (!quote) return { bars: [], invalidRows: 0 };

  const timeZone = result.meta?.exchangeTimezoneName || "Asia/Jakarta";
  const bars: YahooBar[] = [];
  const seenDates = new Set<string>();
  let invalidRows = 0;

  for (let index = 0; index < timestamps.length; index += 1) {
    const timestamp = timestamps[index];
    if (!Number.isFinite(timestamp)) {
      invalidRows += 1;
      continue;
    }
    const tradeDate = dateInTimezone(timestamp, timeZone);
    if (tradeDate > asOfDate) continue;

    const open = quote.open?.[index];
    const high = quote.high?.[index];
    const low = quote.low?.[index];
    const close = quote.close?.[index];
    const volume = quote.volume?.[index];

    if (
      open === null || open === undefined || !Number.isFinite(open) || open <= 0
      || high === null || high === undefined || !Number.isFinite(high) || high <= 0
      || low === null || low === undefined || !Number.isFinite(low) || low <= 0
      || close === null || close === undefined || !Number.isFinite(close) || close <= 0
      || volume === null || volume === undefined || !Number.isFinite(volume) || volume < 0
      || !Number.isInteger(volume)
      || high < Math.max(open, close)
      || low > Math.min(open, close)
      || high < low
    ) {
      invalidRows += 1;
      continue;
    }

    if (seenDates.has(tradeDate)) {
      throw new Error(`${stockCode}: duplicate Yahoo candle for ${tradeDate}`);
    }
    seenDates.add(tradeDate);
    bars.push({
      stockCode,
      tradeDate,
      open: open as number,
      high: high as number,
      low: low as number,
      close: close as number,
      // Yahoo volume has been cross-checked against public IDX Stock Summary;
      // it is in shares, not lots. Zero-volume candles are deliberately retained.
      volume: volume as number,
    });
  }

  bars.sort((left, right) => left.tradeDate.localeCompare(right.tradeDate));
  return { bars, invalidRows };
}

export async function fetchYahooDaily(
  stockCode: string,
  options: {
    asOfDate: string;
    fetchImpl?: typeof fetch;
    retries?: number;
    range?: "10d" | "2y";
  },
): Promise<YahooNormalization> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const retries = options.retries ?? 3;
  const symbol = `${stockCode}.JK`;
  const range = options.range ?? "10d";
  const url = `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}?range=${range}&interval=1d&events=div%2Csplits`;

  for (let attempt = 0; attempt <= retries; attempt += 1) {
    try {
      const response = await fetchImpl(url, {
        headers: { "User-Agent": "Mozilla/5.0 IDX-Screener/1.0" },
        signal: AbortSignal.timeout(10000),
        cache: "no-store",
      });
      if (response.status === 404) return { bars: [], invalidRows: 0 };
      if ((response.status === 429 || response.status >= 500) && attempt < retries) {
        await new Promise((resolve) => setTimeout(resolve, 400 * (attempt + 1) ** 2));
        continue;
      }
      if (!response.ok) {
        throw new Error(`${stockCode}: Yahoo HTTP ${response.status}`);
      }
      const payload = (await response.json()) as YahooChartPayload;
      return normalizeYahooChartPayload(payload, stockCode, options.asOfDate);
    } catch (error) {
      if (attempt >= retries) {
        throw error instanceof Error ? error : new Error(String(error));
      }
      await new Promise((resolve) => setTimeout(resolve, 400 * (attempt + 1) ** 2));
    }
  }
  return { bars: [], invalidRows: 0 };
}

export async function mapWithConcurrency<T, R>(
  items: T[],
  concurrency: number,
  worker: (item: T) => Promise<R>,
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let nextIndex = 0;
  const workers = Array.from({ length: Math.max(1, Math.min(concurrency, items.length)) }, async () => {
    while (true) {
      const index = nextIndex;
      nextIndex += 1;
      if (index >= items.length) return;
      results[index] = await worker(items[index]);
    }
  });
  await Promise.all(workers);
  return results;
}
