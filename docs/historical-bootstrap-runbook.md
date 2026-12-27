# Historical Yahoo Bootstrap — Offline Foundation

## Scope

This is an offline-first persistence and audit layer for an explicitly supplied
ticker list. It is not an IDX universe discovery tool and does not run on a
schedule. It does not call Neon, ETL, migrations, or Production.

The caller injects a downloader with the same signature as
`yfinance_fetcher.download_history(tickers, start_date, end_date)`.
That keeps unit tests network-free and makes an actual download a separate,
deliberate operation.

## Output layout

Given a caller-selected root directory:

```text
historical_bootstrap/
├── data/
│   └── yahoo_adjusted/
│       ├── BBCA.parquet
│       └── ...
└── manifests/
    └── bootstrap_manifest.csv
```

Each ticker is stored separately. The manifest is rewritten atomically after
each ticker so an interrupted run can resume. A ticker is skipped only when
its prior status is SUCCESS, its Parquet file exists, and its SHA-256 checksum
still matches.

## Manifest

The CSV records ticker, source, requested date range, actual first/last date,
raw row count, positive-volume sessions, zero-volume rows, duplicate-date
rows, invalid candle rows, status, error, and payload checksum.

Statuses:
- SUCCESS: a non-empty payload was stored and passed structural checks.
- PARTIAL: reserved for a future source-aware coverage classifier. It is not
  assigned automatically because a short history may reflect an IPO or a
  suspension rather than a failed download.
- FAILED: no payload was returned or the payload could not be persisted.
- REVIEW_REQUIRED: duplicate dates or invalid candle/volume geometry detected.

A SUCCESS status means storage and basic structural checks succeeded. It does
not certify that Yahoo has complete exchange history or that adjusted prices
and volume units are suitable for investment calculations.

## Data semantics and quality policy

- Yahoo data is stored separately from `daily_ohlcv` and ADMD cache files.
- The existing downloader uses `auto_adjust=True`; prices are adjusted.
- Volume units remain UNKNOWN and must be reconciled against an authorized
  exchange source before integration.
- Zero-volume rows are retained in Parquet and counted separately.
- Positive-volume sessions count only rows with complete OHLCV, non-negative
  volume, and valid candle geometry.
- Duplicate dates and invalid rows are retained for audit and force
  REVIEW_REQUIRED; they are not silently dropped.
- The 400-positive-session Swing threshold and exact screening-date positive
  volume requirement remain separate downstream eligibility gates.

## Safe test and future execution

Run the unit suite first. Tests inject synthetic DataFrames and do not contact
Yahoo. A real download must be a separately approved action, use a small
explicitly selected ticker list, and write only to a local/offline output path.
Do not connect this module to Neon or ETL without a separately reviewed change
and explicit authorization.


## Small local test CLI

The CLI has no default universe and refuses more than five distinct tickers.
It requires explicit date bounds, an explicit output directory, and the
`--confirm-yahoo-download` acknowledgement before it invokes Yahoo.

From the repository root on Windows CMD, after installing requirements:

```cmd
python -m src.data_fetcher.historical_bootstrap_cli --ticker BBCA --ticker BBRI --start-date 2025-01-01 --end-date 2026-01-01 --output-dir D:\\IDXBootstrapTest --confirm-yahoo-download
```

The example is a command template, not an instruction to run it now. Select
the tickers and date range deliberately before execution. The end date is
exclusive. Output stays in the chosen local directory. The command does not
write to Neon, trigger ETL, alter Production, or merge the pull request.
