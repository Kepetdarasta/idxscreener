# =============================================================================
# tune_swing.py — Alat penyetelan strategi Cross MA (MA5/MA20 + konfirmasi MACD)
#
# Menjalankan aturan Anda pada histori panjang untuk seluruh universe, lalu
# membandingkan beberapa pengaturan (jendela konfirmasi, aturan keluar, stop loss,
# filter sideways). Data dibagi dua:
#   IN-SAMPLE  (awal)  -> tempat memilih pengaturan
#   OUT-OF-SAMPLE (akhir) -> ujian: apakah pilihan tadi tetap bagus di data yang tak dipakai memilih?
#
# Jalankan dari folder utama repo (butuh internet untuk unduh data Yahoo):
#   py tune_swing.py                        # 5 tahun, biaya 0.4% per putaran, eksekusi di open esok hari
#   py tune_swing.py --period 3y --cost 0.3
#   py tune_swing.py --fill close           # eksekusi di penutupan hari sinyal (sama dengan dashboard)
#   py tune_swing.py --demo                 # data sintetis, tanpa internet (hanya uji alat)
#
# Hasil lengkap disimpan ke data/processed/tune_swing_results.csv
# =============================================================================

import argparse
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config as cfg

NEVER = -10 ** 9
GRID = {
    "window": [3, 5, 10, 15],                                   # jarak maks. MA cross <-> MACD cross (hari bursa)
    "exit": ["both", "either"],                                 # both = MA di bawah & MACD dead cross (aturan Anda)
    "stop": [("none", 0.0), ("pct", 0.08), ("atr", 2.0), ("atr", 3.0)],
    "slope": [False, True],                                     # True = hanya masuk bila MA20 sedang naik
}
BASELINE = (10, "both", ("none", 0.0), False)                   # aturan yang berjalan di dashboard


def prepare(df: pd.DataFrame) -> dict:
    d = df[["Open", "High", "Low", "Close"]].astype(float).dropna().sort_index()
    c = d["Close"]
    ma_f = c.rolling(cfg.MA_CROSS_FAST).mean()
    ma_s = c.rolling(cfg.MA_CROSS_SLOW).mean()
    macd = c.ewm(span=cfg.MACD_FAST, adjust=False).mean() - c.ewm(span=cfg.MACD_SLOW, adjust=False).mean()
    sig = macd.ewm(span=cfg.MACD_SIGNAL, adjust=False).mean()
    pc = c.shift(1)
    tr = pd.concat([d["High"] - d["Low"], (d["High"] - pc).abs(), (d["Low"] - pc).abs()], axis=1).max(axis=1)
    return {
        "dates": d.index, "open": d["Open"].to_numpy(), "close": c.to_numpy(),
        "bull_ma": (ma_f > ma_s).to_numpy(), "bull_macd": (macd > sig).to_numpy(),
        "slope": (ma_s - ma_s.shift(5)).to_numpy(), "atr": tr.rolling(14).mean().to_numpy(),
        "start": max(cfg.MA_CROSS_SLOW, cfg.MACD_SLOW + cfg.MACD_SIGNAL),
    }


def simulate(a: dict, window: int, exit_mode: str, stop: tuple, slope_filter: bool, fill: str) -> list:
    n, cl, op, dates = len(a["close"]), a["close"], a["open"], a["dates"]
    bm, bx = a["bull_ma"], a["bull_macd"]
    stop_kind, stop_val = stop
    trades: list = []
    state, pend, sig_i, fill_i, entry_px, stop_lvl = "flat", None, None, None, None, None
    last_macd_up = last_ma_dn = last_macd_dn = NEVER

    def open_pos(i):
        if fill == "next_open":
            if i + 1 >= n:
                return None
            fi, ep = i + 1, op[i + 1]
        else:
            fi, ep = i, cl[i]
        lvl = None
        if stop_kind == "pct":
            lvl = ep * (1 - stop_val)
        elif stop_kind == "atr" and not np.isnan(a["atr"][i]):
            lvl = ep - stop_val * a["atr"][i]
        return fi, ep, lvl

    def close_pos(i, reason):
        if fill == "next_open" and i + 1 < n:
            xi, xp = i + 1, op[i + 1]
        else:
            xi, xp = i, cl[i]
        worst = min(float(np.min(cl[fill_i:i + 1])) / entry_px - 1, 0.0)
        trades.append({"entry": dates[fill_i], "exit": dates[xi], "ret": xp / entry_px - 1,
                       "days": int((dates[xi] - dates[fill_i]).days), "worst": worst, "reason": reason})

    for i in range(a["start"] + 1, n):
        ma_up = bm[i] and not bm[i - 1]
        macd_up = bx[i] and not bx[i - 1]
        if (not bm[i]) and bm[i - 1]: last_ma_dn = i
        if (not bx[i]) and bx[i - 1]: last_macd_dn = i
        if macd_up: last_macd_up = i
        ok_slope = (not slope_filter) or a["slope"][i] > 0

        if state == "flat":
            if ma_up:
                if i - last_macd_up <= window and bx[i]:
                    if ok_slope:
                        r = open_pos(i)
                        if r: state, sig_i, (fill_i, entry_px, stop_lvl) = "open", i, r
                else:
                    state, pend = "pending", i
        elif state == "pending":
            if not bm[i]:
                state, pend = "flat", None
            elif macd_up:
                state = "flat"
                if ok_slope:
                    r = open_pos(i)
                    if r: state, sig_i, (fill_i, entry_px, stop_lvl) = "open", i, r
                pend = None
            elif i - pend >= window:
                state, pend = "flat", None
        elif state == "open":
            hit = stop_lvl is not None and cl[i] <= stop_lvl
            if exit_mode == "both":
                sig = (not bm[i]) and (not bx[i]) and last_ma_dn > sig_i and last_macd_dn > sig_i
            else:
                sig = ((not bm[i]) and last_ma_dn > sig_i) or ((not bx[i]) and last_macd_dn > sig_i)
            if hit or sig:
                close_pos(i, "stop" if hit else "sinyal")
                state = "flat"
    if state == "open":
        close_pos(n - 1, "akhir")
    return trades


def metrics(tr: list, cost: float) -> dict:
    if not tr:
        return dict(n=0, win=np.nan, avg=np.nan, med=np.nan, pf=np.nan, days=np.nan, worst=np.nan, dd=np.nan)
    r = (np.array([t["ret"] for t in tr]) - cost) * 100
    gain, loss = r[r > 0].sum(), -r[r < 0].sum()
    return dict(n=len(r), win=100 * (r > 0).mean(), avg=r.mean(), med=float(np.median(r)),
                pf=min(gain / loss, 99.0) if loss > 0 else 99.0,
                days=float(np.mean([t["days"] for t in tr])), worst=r.min(),
                dd=float(np.mean([t["worst"] for t in tr])) * 100)


def vs_buy_hold(by_ticker: dict, arrays: dict, lo, hi, cost: float):
    strat, bh = [], []
    for tk, a in arrays.items():
        idx = np.where((a["dates"] >= lo) & (a["dates"] < hi))[0]
        if len(idx) < 30:
            continue
        bh.append(a["close"][idx[-1]] / a["close"][idx[0]] - 1)
        comp = 1.0
        for t in by_ticker.get(tk, []):
            if lo <= t["entry"] < hi:
                comp *= 1 + t["ret"] - cost
        strat.append(comp - 1)
    return (100 * np.mean(strat), 100 * np.mean(bh)) if strat else (np.nan, np.nan)


def demo_data(n_tickers=30, n=1250, seed=11) -> dict:
    rng = np.random.default_rng(seed)
    out = {}
    for k in range(n_tickers):
        drift = np.where(np.sin(np.arange(n) / rng.uniform(40, 90)) > 0, 0.0008, -0.0006)
        c = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.017, n)))
        o = c * (1 + rng.normal(0, 0.004, n))
        out[f"T{k:02d}"] = pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.006, "Low": np.minimum(o, c) * 0.994,
                                         "Close": c}, index=pd.bdate_range("2021-01-04", periods=n))
    return out


def main():
    ap = argparse.ArgumentParser(description="Penyetelan strategi Cross MA")
    ap.add_argument("--period", default="5y", help="histori yfinance (default 5y)")
    ap.add_argument("--cost", type=float, default=0.4, help="biaya total beli+jual per putaran, dalam persen (default 0.4)")
    ap.add_argument("--fill", choices=["next_open", "close"], default="next_open", help="harga eksekusi sinyal")
    ap.add_argument("--split", type=float, default=0.6, help="porsi data awal untuk in-sample (default 0.6)")
    ap.add_argument("--min-trades", type=int, default=30, help="minimal posisi in-sample agar ikut peringkat")
    ap.add_argument("--demo", action="store_true", help="pakai data sintetis (uji alat, tanpa internet)")
    args = ap.parse_args()
    cost = args.cost / 100

    if args.demo:
        ohlcv = demo_data()
    else:
        from src.data_fetcher.yfinance_fetcher import fetch_ohlcv
        ohlcv = fetch_ohlcv(cfg.DEFAULT_UNIVERSE, period=args.period, use_cache=False)
    arrays = {tk: prepare(df) for tk, df in ohlcv.items() if df is not None and len(df) > 150}
    if not arrays:
        sys.exit("Tidak ada data yang cukup.")

    all_dates = sorted(set().union(*[set(a["dates"]) for a in arrays.values()]))
    first = min(a["dates"][a["start"] + 1] for a in arrays.values())
    cut = all_dates[int(len(all_dates) * args.split)]
    end = all_dates[-1] + pd.Timedelta(days=1)
    print(f"\n{len(arrays)} saham | {all_dates[0].date()} s.d. {all_dates[-1].date()} | in-sample < {cut.date()} <= out-of-sample")
    print(f"biaya {args.cost}% per putaran | eksekusi: {'open esok hari' if args.fill == 'next_open' else 'penutupan hari sinyal'}\n")

    rows = []
    for window, ex, stop, slope in itertools.product(GRID["window"], GRID["exit"], GRID["stop"], GRID["slope"]):
        by_t = {tk: [dict(t) for t in simulate(a, window, ex, stop, slope, args.fill)] for tk, a in arrays.items()}
        allt = [dict(t, tk=tk) for tk, ts in by_t.items() for t in ts]
        tr_is = [t for t in allt if t["entry"] < cut]
        tr_os = [t for t in allt if t["entry"] >= cut]
        mi, mo = metrics(tr_is, cost), metrics(tr_os, cost)
        si, bi = vs_buy_hold(by_t, arrays, first, cut, cost)
        so, bo = vs_buy_hold(by_t, arrays, cut, end, cost)
        rows.append({
            "window": window, "keluar": ex, "stop": "tanpa" if stop[0] == "none" else (f"{stop[1]*100:.0f}%" if stop[0] == "pct" else f"{stop[1]:.0f}xATR"),
            "ma20_naik": "ya" if slope else "tidak",
            "IS_n": mi["n"], "IS_win%": mi["win"], "IS_avg%": mi["avg"], "IS_PF": mi["pf"],
            "OS_n": mo["n"], "OS_win%": mo["win"], "OS_avg%": mo["avg"], "OS_med%": mo["med"], "OS_PF": mo["pf"],
            "OS_hari": mo["days"], "OS_terburuk%": mo["worst"], "OS_turun%": mo["dd"],
            "OS_strategi%": so, "OS_buyhold%": bo, "IS_strategi%": si, "IS_buyhold%": bi,
            "_baseline": (window, ex, stop, slope) == BASELINE,
        })

    df = pd.DataFrame(rows)
    out_path = cfg.DATA_PROCESSED_DIR / "tune_swing_results.csv"
    cfg.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df.drop(columns="_baseline").to_csv(out_path, index=False)

    show = ["window", "keluar", "stop", "ma20_naik", "IS_n", "IS_avg%", "IS_PF", "OS_n", "OS_win%", "OS_avg%", "OS_PF",
            "OS_hari", "OS_turun%", "OS_strategi%", "OS_buyhold%"]
    fmt = {"float_format": lambda v: f"{v:.2f}"}
    base = df[df["_baseline"]]
    print("ATURAN SAAT INI (dashboard: jendela 10, keluar both, tanpa stop, tanpa filter)")
    print(base[show].to_string(index=False, **fmt))

    elig = df[df["IS_n"] >= args.min_trades].sort_values("IS_avg%", ascending=False)
    print(f"\n12 PENGATURAN TERBAIK DI IN-SAMPLE (min {args.min_trades} posisi) — lihat apakah kolom OS_ masih bagus")
    print(elig.head(12)[show].to_string(index=False, **fmt))

    print("\nPENGARUH RATA-RATA TIAP PENGATURAN (rata-rata semua kombinasi; lebih tahan terhadap kebetulan)")
    for col in ["window", "keluar", "stop", "ma20_naik"]:
        g = df.groupby(col)[["IS_avg%", "OS_avg%", "OS_PF", "OS_turun%", "OS_hari", "OS_n"]].mean()
        print(f"\n-- {col}")
        print(g.to_string(**fmt))

    print(f"\nHasil lengkap ({len(df)} kombinasi): {out_path}")
    print("Catatan: universe = anggota LQ45 sekarang (bias survivorship); pilih pengaturan yang konsisten di IS dan OS,")
    print("bukan yang sekadar tertinggi di salah satunya. Selisih kecil antar kombinasi umumnya hanya kebetulan.\n")


if __name__ == "__main__":
    main()
