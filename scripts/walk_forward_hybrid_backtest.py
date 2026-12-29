"""Chronological walk-forward evaluation for the Hybrid Stock Screener.

Reads only the dedicated Neon STAGING read-only endpoint. No writes, no Yahoo
fallback, and no future bars are passed into any signal calculation.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path
import sys

# Running a script from scripts/ puts that directory first on sys.path.
# Add the repository root so config and src imports resolve consistently.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from config import DEFAULT_UNIVERSE
from src.data.ohlcv_repository import build_indicator_sessions, fetch_ohlcv_batch
from src.signals.combined_ranker import run_combined

OUTPUT = Path("output/hybrid-walk-forward")
HORIZONS = (5, 10, 20)
STEP = 5
MIN_HISTORY = 80
TRAIN_FRACTION = 0.70
TOP_FRACTION = 0.10
MAX_FACTOR = {
    "admd": 20.0, "swing": 20.0, "trend": 15.0, "structure": 15.0,
    "smc": 10.0, "momentum": 10.0, "volume": 10.0,
}
WEIGHT_SETS = {
    "baseline": {"admd": 20, "swing": 20, "trend": 15, "structure": 15, "smc": 10, "momentum": 10, "volume": 10},
    "signal_led": {"admd": 25, "swing": 25, "trend": 15, "structure": 15, "smc": 5, "momentum": 5, "volume": 10},
    "structure_led": {"admd": 15, "swing": 15, "trend": 15, "structure": 25, "smc": 10, "momentum": 10, "volume": 10},
    "momentum_led": {"admd": 15, "swing": 15, "trend": 10, "structure": 15, "smc": 5, "momentum": 25, "volume": 15},
}


def weighted_score(breakdown: dict, weights: dict) -> float:
    return round(sum(
        (float(breakdown.get(key, 0) or 0) / MAX_FACTOR[key]) * weights[key]
        for key in MAX_FACTOR
    ), 2)


def metrics(rows: list[dict], horizon: int) -> dict:
    key = f"fwd_return_{horizon}"
    mae_key = f"mae_{horizon}"
    usable = [row for row in rows if row.get(key) is not None and row.get(mae_key) is not None]
    if not usable:
        return {"n": 0, "win_rate_pct": None, "mean_return_pct": None, "median_return_pct": None, "mean_mae_pct": None}
    returns = [float(row[key]) for row in usable]
    maes = [float(row[mae_key]) for row in usable]
    return {
        "n": len(usable),
        "win_rate_pct": round(100 * sum(value > 0 for value in returns) / len(returns), 2),
        "mean_return_pct": round(100 * sum(returns) / len(returns), 3),
        "median_return_pct": round(100 * float(pd.Series(returns).median()), 3),
        "mean_mae_pct": round(100 * sum(maes) / len(maes), 3),
        "expectancy_pct": round(100 * sum(returns) / len(returns), 3),
    }


def evaluate_variant(
    rows: list[dict], variant: str, date_set: set[str], label_cutoff: str | None = None,
) -> dict:
    selected_rows = [
        row for row in rows
        if row["date"] in date_set
        and (label_cutoff is None or row["label_end_date"] < label_cutoff)
    ]
    by_date: dict[str, list[dict]] = defaultdict(list)
    for row in selected_rows:
        by_date[row["date"]].append(row)
    picks: list[dict] = []
    previous: set[str] | None = None
    turnovers = []
    for trade_date in sorted(by_date):
        day = by_date[trade_date]
        day.sort(key=lambda item: (-item[f"score_{variant}"], item["ticker"]))
        count = max(1, math.ceil(len(day) * TOP_FRACTION))
        chosen = day[:count]
        tickers = {item["ticker"] for item in chosen}
        if previous is not None and previous:
            turnovers.append(1 - len(previous & tickers) / len(previous))
        previous = tickers
        picks.extend(chosen)
    result = {
        "dates": len(by_date),
        "selected_rows": len(picks),
        "top_fraction": TOP_FRACTION,
        "average_turnover_pct": round(100 * sum(turnovers) / len(turnovers), 2) if turnovers else None,
        "horizons": {str(h): metrics(picks, h) for h in HORIZONS},
    }
    h10 = result["horizons"]["10"]
    if h10["n"]:
        mae = abs(h10["mean_mae_pct"] or 0)
        result["calibration_objective"] = round((h10["mean_return_pct"] or 0) - 0.35 * mae, 4)
    else:
        result["calibration_objective"] = None
    return result


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    batch = fetch_ohlcv_batch(
        DEFAULT_UNIVERSE, source="neon_staging", use_cache=False,
    )
    if not batch.bars:
        raise SystemExit("Neon STAGING returned no OHLCV history.")

    # Indicator-session frames implement Policy A: zero-volume and malformed
    # candles remain stored in the source but never count as indicator sessions.
    sessions = build_indicator_sessions(batch.bars)
    calendar = sorted({
        pd.Timestamp(day).date()
        for frame in sessions.values()
        for day in frame.index
    })
    if len(calendar) < MIN_HISTORY + max(HORIZONS) + 10:
        raise SystemExit(f"Insufficient history for walk-forward test: {len(calendar)} dates.")

    # Every fifth exchange session, leave a complete 20-session forward window.
    checkpoints = calendar[MIN_HISTORY:len(calendar) - max(HORIZONS):STEP]
    if len(checkpoints) < 20:
        raise SystemExit(f"Insufficient walk-forward checkpoints: {len(checkpoints)}.")
    split_at = max(1, min(len(checkpoints) - 1, int(len(checkpoints) * TRAIN_FRACTION)))
    # Purge the last 20 active sessions from calibration: with checkpoints
    # every 5 sessions, the final four training signals must mature before
    # the first validation date, otherwise their forward labels overlap holdout.
    purge_checkpoints = math.ceil(max(HORIZONS) / STEP)
    train_end = split_at - purge_checkpoints
    if train_end < 20:
        raise SystemExit("Insufficient training dates after the 20-session purge.")
    train_dates = {day.isoformat() for day in checkpoints[:train_end]}
    purged_dates = [day.isoformat() for day in checkpoints[train_end:split_at]]
    test_dates = {day.isoformat() for day in checkpoints[split_at:]}

    # Cache per-ticker active-session positions for forward-return calculation.
    indexed = {}
    for ticker, frame in sessions.items():
        clean = frame.sort_index()
        indexed[ticker] = (clean, {pd.Timestamp(day).date(): i for i, day in enumerate(clean.index)})

    observations: list[dict] = []
    for number, checkpoint in enumerate(checkpoints, start=1):
        as_of = checkpoint.isoformat()
        ranked = run_combined(
            tickers=DEFAULT_UNIVERSE,
            as_of_date=checkpoint,
            ohlcv=batch.bars,
        )
        if ranked.empty:
            continue
        for _, row in ranked.iterrows():
            ticker = str(row["ticker"])
            cached = indexed.get(ticker)
            if cached is None:
                continue
            frame, positions = cached
            position = positions.get(checkpoint)
            if position is None:
                continue
            future = frame.iloc[position + 1:position + 1 + max(HORIZONS)]
            if len(future) < max(HORIZONS):
                continue
            entry = float(row["close"])
            if not math.isfinite(entry) or entry <= 0:
                continue
            record = {
                "date": as_of,
                "label_end_date": pd.Timestamp(future.index[max(HORIZONS) - 1]).date().isoformat(),
                "ticker": ticker,
                "close": entry,
                "rank_baseline": int(row["rank"]),
                "category": str(row["category"]),
                "admd_status": row.get("admd_status") or "Tanpa sinyal",
                "score_baseline": float(row["score"]),
                "score_breakdown": row["score_breakdown"],
            }
            for horizon in HORIZONS:
                window = future.iloc[:horizon]
                exit_close = float(window["Close"].iloc[-1])
                record[f"fwd_return_{horizon}"] = exit_close / entry - 1
                record[f"mae_{horizon}"] = min(float(window["Low"].min()) / entry - 1, 0.0)
                record[f"mfe_{horizon}"] = float(window["High"].max()) / entry - 1
            for variant, weights in WEIGHT_SETS.items():
                record[f"score_{variant}"] = weighted_score(row["score_breakdown"], weights)
            observations.append(record)
        print(f"[{number}/{len(checkpoints)}] {as_of}: {len(ranked)} eligible ranked")

    if not observations:
        raise SystemExit("No complete forward-return observations were produced.")

    # Save raw observations, with each historical signal date scored only from
    # information available at that date. Future returns are labels only.
    csv_rows = []
    for row in observations:
        item = {key: value for key, value in row.items() if key != "score_breakdown"}
        for factor, value in row["score_breakdown"].items():
            item[f"factor_{factor}"] = value
        csv_rows.append(item)
    pd.DataFrame(csv_rows).to_csv(OUTPUT / "walk_forward_observations.csv", index=False)

    validation_start = min(test_dates)
    train_summary = {
        variant: evaluate_variant(observations, variant, train_dates, label_cutoff=validation_start)
        for variant in WEIGHT_SETS
    }
    viable = [
        (summary["calibration_objective"], variant)
        for variant, summary in train_summary.items()
        if summary["calibration_objective"] is not None and summary["horizons"]["10"]["n"] >= 100
    ]
    if not viable:
        raise SystemExit("Training sample too small to calibrate weights safely.")
    selected_variant = max(viable)[1]

    test_summary = {
        "baseline": evaluate_variant(observations, "baseline", test_dates),
        "selected": evaluate_variant(observations, selected_variant, test_dates),
    }
    # A holdout comparison is descriptive. Never auto-deploy or auto-edit the
    # production scoring weights from this report.
    report = {
        "source": batch.provenance.source,
        "database_writes": 0,
        "universe_codes_requested": len(DEFAULT_UNIVERSE),
        "tickers_with_history": len(sessions),
        "history_start": calendar[0].isoformat(),
        "history_end": calendar[-1].isoformat(),
        "checkpoint_count": len(checkpoints),
        "checkpoint_step_sessions": STEP,
        "training_dates": [min(train_dates), max(train_dates)],
        "purged_checkpoints": purged_dates,
        "purge_embargo_active_sessions": max(HORIZONS),
        "validation_dates": [min(test_dates), max(test_dates)],
        "forward_horizons_active_sessions": list(HORIZONS),
        "selection_rule": "top 10% by score per screening date; ties by ticker",
        "mae_definition": "minimum low during the next H positive-volume valid sessions divided by entry close, minus one",
        "turnover_definition": "1 - overlap with prior checkpoint's top-decile basket / prior basket size",
        "candidate_weights": WEIGHT_SETS,
        "training_metrics": train_summary,
        "selected_calibration_variant": selected_variant,
        "selected_weights": WEIGHT_SETS[selected_variant],
        "holdout_metrics": test_summary,
        "notes": [
            "All signals are recomputed at each historical as-of date; future bars are not passed to detectors.",
            "A 20-active-session purge separates calibration dates from holdout; training observations are additionally filtered by each ticker's exact 20th future active-session date so no training label crosses into validation.",
            "Forward returns and MAE use the next positive-volume valid sessions for each ticker.",
            "The selected variant is a calibration candidate only; current screener weights are unchanged.",
            "This historical simulation excludes fees, slippage, taxes, market impact and corporate-action adjustment uncertainty.",
            "Results are not a guarantee of future returns and are not a buy/sell recommendation.",
        ],
    }
    (OUTPUT / "walk_forward_summary.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8",
    )

    # Validation deciles: check whether higher scores actually separate returns.
    validation_rows = [row for row in observations if row["date"] in test_dates]
    decile_rows = []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in validation_rows:
        grouped[row["date"]].append(row)
    for trade_date, day in grouped.items():
        day.sort(key=lambda item: (-item[f"score_{selected_variant}"], item["ticker"]))
        size = len(day)
        for index, row in enumerate(day):
            decile = min(10, int(index * 10 / max(size, 1)) + 1)
            decile_rows.append({**row, "decile": decile})
    decile_summary = []
    for decile in range(1, 11):
        group = [row for row in decile_rows if row["decile"] == decile]
        decile_summary.append({
            "decile": decile,
            "n": len(group),
            **{f"h{h}_{key}": value for h in HORIZONS for key, value in metrics(group, h).items()},
        })
    pd.DataFrame(decile_summary).to_csv(OUTPUT / "validation_deciles.csv", index=False)
    print(json.dumps({
        "selected_calibration_variant": selected_variant,
        "holdout_metrics": test_summary,
        "observations": len(observations),
        "output": str(OUTPUT),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
