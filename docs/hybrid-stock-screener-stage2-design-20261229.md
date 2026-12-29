# Tahap 2 — Hybrid Stock Screener (2026-12-29)

## Purpose
Upgrade the existing ADMD + Swing combination into an explainable, full-eligible-universe ranking. The screen is a heuristic prioritization tool for a multi-day to multi-week swing horizon; it is not a return forecast or buy/sell recommendation.

## Data contract
- Source: canonical persisted Neon `daily_ohlcv` plus active `stocks` master.
- No implicit Yahoo fetch, external paid data, vendor contact, or special access.
- Screening date: latest trade date present in active-stock OHLCV.
- Eligibility: valid OHLC candle with positive volume on the exact screening date.
- Policy A: zero-volume candles remain in storage but are excluded from indicator sessions. A stock without a valid positive-volume candle on the screening date is excluded from that day's ranking but remains in master/history.
- No-history tickers remain visible in the master and are not fabricated into a screener row.

## Components and scoring (0–100)
| Component | Maximum | Rule |
|---|---:|---|
| Wyckoff ADMD | 20 | Existing accumulation / mark-up bullish strength, capped 0–10 then scaled ×2 |
| Swing | 20 | Existing Swing Setup / MA / MACD bullish strength, capped 0–10 then scaled ×2 |
| Trend | 15 | Close above MA50: 10; above MA50 with rising MA50 slope over 10 sessions: 15 |
| Market Structure | 15 | Confirmed pivot HH+HL: 15; mixed/range: 7; LH+LL or insufficient: 0 |
| SMC location | 10 | Close in lower 40% of 60-session high-low range: Discount 10; middle 40–60%: Equilibrium 7; upper 40%: Premium 3 |
| Momentum | 10 | 20- and 60-session price returns, each linearly mapped from -10% (0) to +10% (5), clipped to 0–5 |
| Volume | 10 | Latest positive-volume session versus the mean of the preceding 20 positive-volume sessions; ratio ×5, clipped to 0–10 |

Total maximum is 100. Missing components receive zero points and are displayed as insufficient; missing data is never silently treated as neutral or bullish.

## Market-structure and SMC semantics
- Pivots require two bars on the left and two bars on the right, so the latest two pivot highs/lows are confirmed rather than provisional.
- Bullish structure requires both latest pivot high and latest pivot low to exceed their respective prior pivots (HH + HL).
- Bearish structure requires both latest pivot high and latest pivot low to be lower (LH + LL); other combinations are range/mixed.
- Premium / Discount / Equilibrium is an explicitly labelled 60-session range-position proxy. It is not a claim that institutional order blocks, fair-value gaps, liquidity pools, or order flow have been identified.

## Candidate classes
- Konfirmasi kuat: score >=75, ADMD Mark Up, Swing Confirmed Bullish, bullish market structure, close above MA50, and no detected bearish risk flags.
- Konfirmasi awal: score >=60, bullish ADMD and Swing, no bearish market structure or below-MA50 conflict.
- Pantau: score >=45, at least one bullish signal, no bearish market structure or below-MA50 conflict.
- Waspada: below thresholds, explicit bearish warning, bearish structure, or insufficient confluence.
- Any detected ADMD bearish, Swing bearish, below-MA50, or bearish market-structure flag blocks a bullish candidate label.

## Output
- Every eligible ticker is ranked, including tickers with no current signal. This avoids presenting a signal-only subset as the entire screened universe.
- The page shows search by ticker/company, sector filter, 25/50/100 pagination, signal category counts, factor-level score breakdown, SMC zone, structure, 20-session momentum, volume ratio, price, ATR stop/target when Swing Setup provides them, and reason/risk flags.
- The Python research ranker and web TypeScript engine share the same factor weights and candidate thresholds; golden fixtures and unit tests guard parity.

## Staging baseline (read-only audit, 2026-12-29)
- Active master: 945 stocks.
- Stocks with OHLCV history: 917.
- Persisted OHLCV rows: 429,472.
- Latest screening date: 2026-12-29.
- Eligible exact-date positive-volume candles: 809.
- Stocks with at least 58 positive-volume sessions: 894.
- No schema migration or database write is required for this screener stage.

## Validation and release gates
1. Python compile and full unit suite.
2. Web ESLint, TypeScript, unit tests, and Next.js production build.
3. Preview deployment must read only the staging branch and pass runtime read-only checks.
4. Preview smoke tests must verify 809-row eligible coverage (or explain any change in the current snapshot), 25-row default pagination, ticker search, sector filter, category filter, exact-date eligibility, no-history handling, and score breakdown.
5. Compare a sample of screen results with independently calculated factor values and verify Python/TypeScript golden parity.
6. No Production DB write, migration, ETL schedule change, PR merge, or Production promotion as part of this Stage 2 development branch. Release requires separate owner approval after the preview report.

## Known limitations for this iteration
- SMC zone is a 60-session price-range proxy, not full SMC order-block/FVG/liquidity analysis.
- Momentum is absolute price momentum, not relative strength versus IHSG; no benchmark series has been validated in the current public-data contract.
- Existing ADMD and Swing detector strengths remain heuristic scores and need out-of-sample backtest calibration before any claim of predictive edge.
- Stop and target are displayed only when the existing Swing Setup computes an ATR-based trade plan.
- The current screen computes over the persisted OHLCV history in the server request. HTML output is paginated to 25/50/100 rows; a future database-side aggregate/cache can be considered after profiling.

