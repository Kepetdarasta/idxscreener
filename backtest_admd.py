# =============================================================================
# backtest_admd.py — Backtest sinyal ADMD, Mark Up (trade setup), dan Kombinasi
#
# Memutar ulang detektor ASLI (accumulation/distribution/markup/markdown + risk_manager)
# pada setiap hari bursa historis, dengan data yang hanya sampai hari itu (tanpa mengintip).
# Lalu mengukur apa yang terjadi pada harga sesudahnya, dibandingkan dengan rata-rata
# semua saham pada hari yang sama (patokan: kalau sinyal tidak berguna, selisihnya ~0).
#
# Jalankan dari folder utama repo (butuh internet untuk unduh data Yahoo):
#   py backtest_admd.py                 # 5 tahun, biaya 0.4%, eksekusi di open esok hari
#   py backtest_admd.py --reuse         # pakai sinyal harian tersimpan (lewati bagian lambat)
#   py backtest_admd.py --period 3y --cost 0.3 --horizons 5,10,20
#   py backtest_admd.py --demo          # data sintetis, tanpa internet (hanya uji alat)
#
# Keluaran: ringkasan di layar + data/processed/backtest_*.csv
# =============================================================================

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config as cfg

WINDOW = 130            # jumlah bar terakhir yang diberikan ke detektor (produksi memakai ~120)
WARMUP = 60             # bar minimal sebelum sinyal dihitung
_WARNED = False
PRIORITY = {"Mark Down": 4, "Mark Up": 3, "Distribusi": 2, "Akumulasi": 1}   # sama dengan ETL
CODE = {None: 0, "Akumulasi": 1, "Mark Up": 2, "Distribusi": 3, "Mark Down": 4}
LABEL_OF_CODE = {1: "Akumulasi", 2: "Mark Up", 3: "Distribusi", 4: "Mark Down"}
EXPECT = {"Akumulasi": 1, "Mark Up": 1, "Distribusi": -1, "Mark Down": -1,
          "kuat": 1, "awal": 1, "fase": 1, "waspada": -1,
          "swing: semua masuk": 1, "swing: masuk + fase mendukung": 1, "swing: masuk tanpa fase mendukung": 1}


# ───────────────────────────── sinyal harian (detektor asli) ──────────────────

def detect_day(window: dict) -> pd.DataFrame:
    """Jalankan keempat detektor + trade setup pada satu hari; satu sinyal per saham (prioritas seperti ETL)."""
    from src.signals import accumulation, distribution, markup, markdown, risk_manager
    parts = []
    for mod in (accumulation, distribution, markup, markdown):
        try:
            r = mod.detect(window)
        except Exception:
            continue
        if r is not None and not r.empty:
            parts.append(r)
    if not parts:
        return pd.DataFrame()
    comb = pd.concat(parts, ignore_index=True)
    try:
        comb = risk_manager.attach_trade_setup(comb, window)
    except Exception as e:
        global _WARNED
        if not _WARNED:
            _WARNED = True
            print(f"  PERINGATAN: trade setup Stage 3 gagal ({e!r}). Pastikan STAGE3_* ada di config.py; "
                  "tanpa itu Mark Up tidak disaring RR dan hasilnya berbeda dari dashboard.", flush=True)
    if comb.empty:
        return comb
    comb["_p"] = comb["signal"].map(PRIORITY).fillna(0)
    comb = comb.sort_values(["ticker", "_p", "strength"], ascending=[True, False, False])
    return comb.drop_duplicates("ticker").drop(columns="_p")


def compute_signals(ohlcv: dict, all_dates, step: int = 1) -> pd.DataFrame:
    tickers = list(ohlcv)
    pos = {tk: ohlcv[tk].index.get_indexer(all_dates) for tk in tickers}
    rows, t0, total = [], time.time(), len(range(WARMUP, len(all_dates), step))
    for k, di in enumerate(range(WARMUP, len(all_dates), step)):
        window = {}
        for tk in tickers:
            p = pos[tk][di]
            if p >= WARMUP:
                window[tk] = ohlcv[tk].iloc[max(0, p - WINDOW + 1):p + 1]
        res = detect_day(window)
        for r in (res.to_dict("records") if len(res) else []):
            rows.append({"date": all_dates[di], "ticker": r["ticker"], "signal": r["signal"],
                         "strength": r.get("strength"), "close": r.get("close"),
                         "stop": r.get("stop_loss"), "target": r.get("target_price"), "rr": r.get("risk_reward_ratio")})
        if (k + 1) % 100 == 0:
            el = time.time() - t0
            print(f"  sinyal harian: {k + 1}/{total} hari ({el / 60:.1f} menit, sisa ~{el / (k + 1) * (total - k - 1) / 60:.1f} menit)", flush=True)
    return pd.DataFrame(rows)


# ───────────────────────────── status swing harian (aturan dashboard) ─────────

def swing_states(close: pd.Series):
    """Status harian aturan Cross MA: state 0=flat 1=pending 2=open; warn 0/1=MA di bawah/2=MACD dead; entry=hari posisi dibuka."""
    c = close.astype(float)
    n = len(c)
    fast, slow = cfg.MA_CROSS_FAST, cfg.MA_CROSS_SLOW
    start = max(slow, cfg.MACD_SLOW + cfg.MACD_SIGNAL)
    win = getattr(cfg, "SWING_CONFIRM_WINDOW", 10)
    state, warn, entry = np.zeros(n, np.int8), np.zeros(n, np.int8), np.zeros(n, bool)
    if n <= start + 2:
        return state, warn, entry
    macd_s = c.ewm(span=cfg.MACD_FAST, adjust=False).mean() - c.ewm(span=cfg.MACD_SLOW, adjust=False).mean()
    bm = (c.rolling(fast).mean() > c.rolling(slow).mean()).to_numpy()
    bx = (macd_s > macd_s.ewm(span=cfg.MACD_SIGNAL, adjust=False).mean()).to_numpy()
    st, pend, ent = "flat", None, None
    l_mu = l_md = l_xd = -10 ** 9
    for i in range(start + 1, n):
        ma_up = bm[i] and not bm[i - 1]
        mx_up = bx[i] and not bx[i - 1]
        if (not bm[i]) and bm[i - 1]: l_md = i
        if (not bx[i]) and bx[i - 1]: l_xd = i
        if mx_up: l_mu = i
        if st == "flat":
            if ma_up:
                if i - l_mu <= win and bx[i]:
                    st, ent = "open", i; entry[i] = True
                else:
                    st, pend = "pending", i
        elif st == "pending":
            if not bm[i]: st, pend = "flat", None
            elif mx_up: st, ent = "open", i; entry[i] = True
            elif i - pend >= win: st, pend = "flat", None
        elif st == "open":
            if (not bm[i]) and (not bx[i]) and l_md > ent and l_xd > ent:
                st, ent = "flat", None
        state[i] = {"flat": 0, "pending": 1, "open": 2}[st]
        if st == "open":
            warn[i] = 1 if not bm[i] else (2 if not bx[i] else 0)
    return state, warn, entry


def category(phase_code, st, warn):
    """Sama persis dengan aturan tab Kombinasi (lib/combo.ts)."""
    good, bad = phase_code in (1, 2), phase_code in (3, 4)
    if st == 2:
        if bad or warn: return "waspada"
        return "kuat" if good else None
    if st == 1:
        return "awal" if good else None
    return "fase" if good else None


# ───────────────────────────── imbal hasil ke depan ───────────────────────────

def forward_returns(ohlcv: dict, dates, horizons, fill):
    """Panel (hari x saham) return dari harga masuk ke penutupan h bar setelah hari sinyal."""
    tickers = list(ohlcv)
    out = {h: np.full((len(dates), len(tickers)), np.nan) for h in horizons}
    for j, tk in enumerate(tickers):
        df = ohlcv[tk]
        o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
        n = len(c)
        for h in horizons:
            if n <= h + 1:
                continue
            idx = np.arange(n - h)
            entry = o[idx + 1] if fill == "next_open" else c[idx]
            r = np.full(n, np.nan)
            r[idx] = c[idx + h] / entry - 1
            out[h][:, j] = pd.Series(r, index=df.index).reindex(dates).to_numpy()
    bench = {}
    for h in horizons:
        cnt = np.sum(~np.isnan(out[h]), axis=1)
        m = np.nansum(out[h], axis=1) / np.maximum(cnt, 1)
        m[cnt < 20] = np.nan                      # patokan hanya bila minimal 20 saham punya data
        bench[h] = m
    return out, bench


def first_events(flag: np.ndarray, cooldown: int) -> np.ndarray:
    """Hari pertama kejadian baru: flag aktif, dan tidak aktif selama `cooldown` hari sebelumnya."""
    prev = np.zeros_like(flag, bool)
    for k in range(1, cooldown + 1):
        prev[k:] |= flag[:-k]
    return flag & ~prev


def make_events(mask, dates, tickers, fwd, bench, horizons, label, score=None):
    rows, cols = np.nonzero(mask)
    d = {"date": dates[rows], "ticker": np.array(tickers)[cols], "label": label}
    d["score"] = score[rows, cols] if score is not None else np.nan
    for h in horizons:
        r = fwd[h][rows, cols]
        d[f"r{h}"] = r
        d[f"x{h}"] = r - bench[h][rows]
    return pd.DataFrame(d)


def summarize(ev: pd.DataFrame, label: str, horizons, cost: float, cut) -> list:
    out = []
    for h in horizons:
        e = ev[ev[f"r{h}"].notna() & ev[f"x{h}"].notna()]
        if len(e) == 0:
            continue
        x = e[f"x{h}"]
        monthly = x.groupby(e["date"].dt.to_period("M")).mean()   # kluster bulanan: tanda tumpang tindih & korelasi pasar
        sd = monthly.std(ddof=1) if len(monthly) >= 6 else np.nan
        t = monthly.mean() / (sd / np.sqrt(len(monthly))) if sd and sd > 0 else np.nan
        xi, xo = x[e["date"] < cut], x[e["date"] >= cut]
        out.append({"kelompok": label, "hari": h, "n": len(e), "ret%": 100 * e[f"r{h}"].mean(), "selisih%": 100 * x.mean(),
                    "median_sel%": 100 * x.median(), "menang%": 100 * (x > 0).mean(), "t_bulanan": t,
                    "IS_n": len(xi), "IS_sel%": 100 * xi.mean() if len(xi) else np.nan,
                    "OS_n": len(xo), "OS_sel%": 100 * xo.mean() if len(xo) else np.nan,
                    "bersih%": 100 * (e[f"r{h}"].mean() - cost)})
    return out


T_BUKTI = 2.5   # ambang |t| untuk "TERBUKTI": sengaja lebih ketat dari 2 karena puluhan pengujian dijalankan sekaligus


def verdict(row, group: pd.DataFrame) -> str:
    """TERBUKTI = |t| >= 2.5, paruh awal & akhir searah, DAN horizon lain di kelompok yang sama searah dengan |t| >= 1."""
    t, sign = row["t_bulanan"], EXPECT.get(row["kelompok"], 1)
    if np.isnan(t) or row["IS_n"] < 10 or row["OS_n"] < 10:
        return "data kurang"
    sg = np.sign(row["selisih%"])
    if abs(t) < 1:
        return "tidak terbukti"
    if not (np.sign(row["IS_sel%"]) == np.sign(row["OS_sel%"]) == sg):
        return "tidak konsisten"
    other = group[group["hari"] != row["hari"]]
    support = bool(((np.sign(other["selisih%"]) == sg) & (other["t_bulanan"].abs() >= 1)).any())
    arah = "searah" if sg == sign else "BERLAWANAN"
    if abs(t) >= T_BUKTI and support:
        return f"TERBUKTI {arah}"
    return f"lemah ({arah})"


def add_verdicts(sm: pd.DataFrame) -> pd.DataFrame:
    v = {}
    for _, g in sm.groupby("kelompok", sort=False):
        for idx, row in g.iterrows():
            v[idx] = verdict(row, g)
    sm["bukti"] = pd.Series(v)
    return sm


# ───────────────────────────── simulasi trade setup Mark Up ───────────────────

def simulate_setup(o, h, l, c, i, stop, target, fill, max_days=40):
    """Return (hasil, harga_masuk, harga_keluar) | None bila batal. Stop dianggap kena lebih dulu bila stop & target di hari yang sama."""
    n = len(c)
    if fill == "next_open":
        if i + 1 >= n:
            return None
        start, ep = i + 1, o[i + 1]
    else:
        start, ep = i, c[i]
    if not (stop < ep < target):
        return None
    last = min(n - 1, start + max_days - 1)
    for j in range(start, last + 1):
        if j > i and o[j] <= stop: return "stop", ep, o[j]
        if l[j] <= stop: return "stop", ep, stop
        if j > i and o[j] >= target: return "target", ep, o[j]
        if h[j] >= target: return "target", ep, target
    return "waktu", ep, c[last]


def setup_report(sig: pd.DataFrame, ohlcv: dict, fill: str, cost: float):
    mu = sig[(sig["signal"] == "Mark Up") & sig["stop"].notna() & sig["target"].notna()]
    res = []
    for r in mu.itertuples(index=False):
        df = ohlcv[r.ticker]
        i = df.index.get_loc(r.date)
        out = simulate_setup(df["Open"].to_numpy(float), df["High"].to_numpy(float), df["Low"].to_numpy(float),
                             df["Close"].to_numpy(float), i, float(r.stop), float(r.target), fill)
        if out is None:
            res.append({"date": r.date, "hasil": "batal", "ret": np.nan, "R": np.nan, "rr": r.rr})
            continue
        kind, ep, xp = out
        res.append({"date": r.date, "hasil": kind, "ret": xp / ep - 1 - cost, "R": (xp - ep) / (ep - float(r.stop)), "rr": r.rr})
    return pd.DataFrame(res)


# ───────────────────────────── data ───────────────────────────────────────────

def demo_data(n_tickers=30, n=1300, seed=5) -> dict:
    rng = np.random.default_rng(seed)
    out = {}
    for k in range(n_tickers):
        vol = np.where(np.sin(np.arange(n) / rng.uniform(25, 60)) > 0.6, 0.007, 0.018)      # fase tenang (konsolidasi) & ramai
        drift = np.where(np.sin(np.arange(n) / rng.uniform(50, 120)) > 0, 0.0005, -0.0004)
        c = 100 * np.exp(np.cumsum(drift + rng.normal(0, 1, n) * vol))
        o = c * (1 + rng.normal(0, 0.004, n))
        v = rng.lognormal(14, 0.35, n) * (1 + 3 * (vol > 0.01) * rng.random(n))
        out[f"T{k:02d}"] = pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.006, "Low": np.minimum(o, c) * 0.994,
                                         "Close": c, "Volume": v}, index=pd.bdate_range("2021-01-04", periods=n))
    return out


def load_data(args) -> dict:
    if args.demo:
        from src.data_fetcher.yfinance_fetcher import _process_df
        return {tk: _process_df(df) for tk, df in demo_data().items()}

    # Backtests share the canonical source boundary and normalization as live screeners.
    from src.data.ohlcv_repository import fetch_canonical_ohlcv
    batch = fetch_canonical_ohlcv(
        cfg.DEFAULT_UNIVERSE,
        period=args.period,
        use_cache=False,
    )
    return batch.bars


# ───────────────────────────── utama ──────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(description="Backtest ADMD & Kombinasi")
    ap.add_argument("--period", default="5y")
    ap.add_argument("--cost", type=float, default=0.4, help="biaya beli+jual per putaran, persen (default 0.4)")
    ap.add_argument("--fill", choices=["next_open", "close"], default="next_open")
    ap.add_argument("--horizons", default="5,10,20")
    ap.add_argument("--cooldown", type=int, default=5, help="hari tanpa sinyal sebelum sebuah kejadian dihitung baru")
    ap.add_argument("--split", type=float, default=0.6)
    ap.add_argument("--step", type=int, default=1, help="hitung sinyal tiap N hari (default 1 = setiap hari)")
    ap.add_argument("--reuse", action="store_true", help="pakai sinyal harian tersimpan")
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args(argv)
    cost, horizons = args.cost / 100, [int(x) for x in args.horizons.split(",")]

    ohlcv = {tk: df for tk, df in load_data(args).items() if df is not None and len(df) > 200}
    if not ohlcv:
        sys.exit("Data tidak cukup.")
    tickers = list(ohlcv)
    dates = pd.DatetimeIndex(sorted(set().union(*[set(df.index) for df in ohlcv.values()])))
    cut = dates[int(len(dates) * args.split)]
    print(f"\n{len(tickers)} saham | {dates[0].date()} s.d. {dates[-1].date()} | paruh awal < {cut.date()} <= paruh akhir")
    print(f"biaya {args.cost}% per putaran | eksekusi: {'open esok hari' if args.fill == 'next_open' else 'penutupan hari sinyal'} | kejadian baru = {args.cooldown} hari tanpa sinyal\n")

    cfg.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    sig_path = cfg.DATA_PROCESSED_DIR / "backtest_signals.csv"
    if args.reuse and sig_path.exists():
        sig = pd.read_csv(sig_path, parse_dates=["date"])
        print(f"Memakai sinyal tersimpan: {sig_path} ({len(sig)} baris)")
    else:
        print("Menghitung sinyal harian dengan detektor asli (bagian paling lama)...")
        sig = compute_signals(ohlcv, dates, args.step)
        sig.to_csv(sig_path, index=False)
    if sig.empty:
        sys.exit("Tidak ada sinyal sama sekali.")

    T, N = len(dates), len(tickers)
    di, tj = dates.get_indexer(sig["date"]), pd.Index(tickers).get_indexer(sig["ticker"])
    phase = np.zeros((T, N), np.int8)
    score = np.full((T, N), np.nan)
    phase[di, tj] = sig["signal"].map(CODE).fillna(0).to_numpy()
    score[di, tj] = 10 * sig["strength"].to_numpy(float)

    fwd, bench = forward_returns(ohlcv, dates, horizons, args.fill)

    swing = np.zeros((T, N), np.int8); warn = np.zeros((T, N), np.int8); sw_entry = np.zeros((T, N), bool)
    for j, tk in enumerate(tickers):
        s, w, e = swing_states(ohlcv[tk]["Close"])
        ix = dates.get_indexer(ohlcv[tk].index)
        swing[ix, j], warn[ix, j], sw_entry[ix, j] = s, w, e

    cat = np.full((T, N), "", dtype=object)
    for i in range(T):
        for j in range(N):
            cat[i, j] = category(phase[i, j], swing[i, j], warn[i, j]) or ""

    groups = []
    for code, name in LABEL_OF_CODE.items():
        groups.append((name, first_events(phase == code, args.cooldown)))
    for name in ["kuat", "awal", "fase", "waspada"]:
        groups.append((name, first_events(cat == name, args.cooldown)))
    good = (phase == 1) | (phase == 2)
    groups += [("swing: semua masuk", sw_entry), ("swing: masuk + fase mendukung", sw_entry & good),
               ("swing: masuk tanpa fase mendukung", sw_entry & ~good)]

    events, summary = [], []
    for name, mask in groups:
        ev = make_events(mask, dates, tickers, fwd, bench, horizons, name, score)
        events.append(ev)
        summary += summarize(ev, name, horizons, cost, cut)
    sm = pd.DataFrame(summary)
    sm = add_verdicts(sm)
    pd.concat(events).to_csv(cfg.DATA_PROCESSED_DIR / "backtest_events.csv", index=False)
    sm.to_csv(cfg.DATA_PROCESSED_DIR / "backtest_ringkasan.csv", index=False)

    pd.set_option("display.width", 250)
    show = ["kelompok", "hari", "n", "ret%", "selisih%", "median_sel%", "menang%", "t_bulanan", "IS_sel%", "OS_sel%", "bersih%", "bukti"]
    fmt = {"float_format": lambda v: f"{v:.2f}"}
    print("\n" + "=" * 100)
    print("A. SINYAL ADMD — kejadian baru, dibanding rata-rata semua saham pada hari yang sama")
    print("   selisih% = return sinyal dikurangi rata-rata universe (0 = tidak ada keunggulan)")
    print("   harapan: Akumulasi/Mark Up > 0 ; Distribusi/Mark Down < 0")
    print("=" * 100)
    print(sm[sm["kelompok"].isin(LABEL_OF_CODE.values())][show].to_string(index=False, **fmt))
    print("\n" + "=" * 100)
    print("B. KOMBINASI — kategori tab Kombinasi (harapan: kuat/awal/fase > 0 ; waspada < 0)")
    print("=" * 100)
    print(sm[sm["kelompok"].isin(["kuat", "awal", "fase", "waspada"])][show].to_string(index=False, **fmt))
    print("\n" + "=" * 100)
    print("C. APAKAH FASE ADMD MEMPERBAIKI SINYAL SWING? (hari sinyal swing = hari posisi dibuka)")
    print("=" * 100)
    print(sm[sm["kelompok"].str.startswith("swing")][show].to_string(index=False, **fmt))

    print("\n" + "=" * 100)
    print("D. APAKAH SKOR MEMBEDAKAN? (selisih rata-rata, paruh skor atas vs bawah, horizon terpanjang)")
    print("=" * 100)
    hmax = max(horizons)
    for name in LABEL_OF_CODE.values():
        ev = pd.concat(events)
        e = ev[(ev["label"] == name) & ev["score"].notna() & ev[f"x{hmax}"].notna()]
        if len(e) < 20 or e["score"].nunique() < 3:
            print(f"  {name:11s} n={len(e)} (terlalu sedikit/skor seragam)"); continue
        med = e["score"].median()
        hi, lo = e[e["score"] > med], e[e["score"] <= med]
        print(f"  {name:11s} skor atas: n={len(hi):4d} selisih {100 * hi[f'x{hmax}'].mean():+.2f}% | skor bawah: n={len(lo):4d} selisih {100 * lo[f'x{hmax}'].mean():+.2f}%")

    print("\n" + "=" * 100)
    print("E. TRADE SETUP MARK UP (entry/stop/target dari sistem; maks 40 hari; stop dianggap kena lebih dulu bila sehari sama)")
    print("=" * 100)
    sr = setup_report(sig, ohlcv, args.fill, cost)
    if sr.empty:
        print("  Tidak ada sinyal Mark Up dengan trade setup pada periode ini.")
    else:
        done = sr[sr["hasil"] != "batal"]
        print(f"  sinyal Mark Up bersetup: {len(sr)} | batal (harga masuk di luar stop-target): {int((sr['hasil'] == 'batal').sum())} | disimulasikan: {len(done)}")
        if len(done):
            print(f"  target tercapai {100 * (done['hasil'] == 'target').mean():.0f}% | stop kena {100 * (done['hasil'] == 'stop').mean():.0f}% | habis waktu {100 * (done['hasil'] == 'waktu').mean():.0f}%")
            print(f"  rata-rata return bersih {100 * done['ret'].mean():+.2f}% | rata-rata R {done['R'].mean():+.2f} | RR yang dijanjikan rata-rata {pd.to_numeric(done['rr'], errors='coerce').mean():.2f}")
    print(f"\nHasil lengkap: {cfg.DATA_PROCESSED_DIR / 'backtest_ringkasan.csv'} dan backtest_events.csv")
    print("CATATAN: 'TERBUKTI' butuh |t| >= 2.5, paruh awal & akhir searah, dan dukungan horizon lain. Tetap waspada: puluhan pengujian")
    print("dijalankan sekaligus, jadi satu hasil yang berdiri sendiri bisa kebetulan. Universe = anggota LQ45 sekarang (bias survivorship).\n")


if __name__ == "__main__":
    main()
