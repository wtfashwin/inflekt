"""Price metrics from NSE bhavcopy files (sec_bhavdata_full_DDMMYYYY.csv).

Feeds the J-curve's last step (re-rating) and the sector-tailwind proxy.

Corporate actions. Two signals, combined:
1. PREV_CLOSE gap. When NSE reports a PREV_CLOSE that differs from the previous
   session's CLOSE, the ratio is applied to earlier prices. NSE does this only for
   some actions (seen: a 10:1 consolidation, a 1:3 split).
2. Impossible move. Most splits and bonuses are NOT reflected in PREV_CLOSE in this
   file (checked: TATAINVEST 1:10 on 2025-10-14, ANGELONE 1:10 on 2026-02-26). NSE
   price bands cap normal daily moves at 20%, so a one-day move beyond the limits
   below is treated as a corporate action, snapped to the nearest clean ratio.
Known gap: small bonuses (1:3 and smaller, a 9-25% drop) look like normal moves and
are not adjusted. Production needs NSE's corporate-action file or a licensed feed.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SERIES = {"EQ", "BE", "BZ"}
ADJ_THRESHOLD = 0.005
MAX_EVENT_SHARE = 0.2  # more "events" than this on one date means a session is missing
GUARD_MIN_STOCKS = 20  # the share test needs a market-wide sample to mean anything
MOVE_LOW, MOVE_HIGH = 0.70, 1.45  # one-day close/prev_close outside this band is not a normal move
CLEAN_RATIOS = np.array([1 / 20, 1 / 10, 1 / 8, 1 / 6, 1 / 5, 1 / 4, 1 / 3, 2 / 5, 1 / 2, 2 / 3, 2, 3, 4, 5, 10, 20])
SNAP_TOLERANCE = np.log(1.10)


def impossible_move_factor(move: pd.Series) -> pd.Series:
    """Adjustment factor for one-day moves no price band allows; 1.0 elsewhere."""
    factor = pd.Series(1.0, index=move.index)
    hit = move.notna() & ((move < MOVE_LOW) | (move > MOVE_HIGH))
    for idx, value in move[hit].items():
        dist = np.abs(np.log(value / CLEAN_RATIOS))
        nearest = int(dist.argmin())
        if dist[nearest] <= SNAP_TOLERANCE:
            factor[idx] = CLEAN_RATIOS[nearest]
        elif value < 0.5 or value > 2.0:
            factor[idx] = value  # demerger or relisting: best available estimate
    return factor
WINDOWS = {"ret_1m_pct": 21, "ret_3m_pct": 63, "ret_6m_pct": 126, "ret_1y_pct": 252}
MIN_TURNOVER_CR = 0.5  # 20-day average traded value needed to enter the percentile ranks
MIN_SECTOR_MEMBERS = 5


def load_bhav(folder: Path) -> pd.DataFrame:
    frames = []
    for path in sorted(folder.glob("sec_bhavdata_full_*.csv")):
        df = pd.read_csv(path, skipinitialspace=True, dtype=str)
        df.columns = [c.strip() for c in df.columns]
        frames.append(df)
    raw = pd.concat(frames, ignore_index=True)
    raw = raw[raw["SERIES"].str.strip().isin(SERIES)].copy()
    raw["date"] = pd.to_datetime(raw["DATE1"].str.strip(), format="%d-%b-%Y")
    numeric = {
        "PREV_CLOSE": "prev_close", "HIGH_PRICE": "high", "LOW_PRICE": "low",
        "CLOSE_PRICE": "close", "TTL_TRD_QNTY": "volume", "TURNOVER_LACS": "turnover_lacs",
        "DELIV_PER": "deliv_pct",
    }
    out = pd.DataFrame({"symbol": raw["SYMBOL"].str.strip(), "series": raw["SERIES"].str.strip(), "date": raw["date"]})
    for src, dst in numeric.items():
        out[dst] = pd.to_numeric(raw[src].str.strip(), errors="coerce")
    # NSE sometimes serves the same file under two dates (e.g. around holidays): keep one row per day.
    out = out.drop_duplicates(["symbol", "date"], keep="last")
    return out.sort_values(["symbol", "date"]).reset_index(drop=True)


def adjust(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    prev_close_seen = df.groupby("symbol")["close"].shift(1)
    gap = df["prev_close"] / prev_close_seen
    gap = gap.where((gap - 1).abs() > ADJ_THRESHOLD, 1.0).fillna(1.0)
    # A missing session makes PREV_CLOSE differ for most stocks at once. Real corporate
    # actions never hit a large share of the market on one day, so refuse to adjust.
    by_date = (gap != 1.0).groupby(df["date"]).agg(["mean", "size"])
    suspect = by_date[(by_date["mean"] > MAX_EVENT_SHARE) & (by_date["size"] >= GUARD_MIN_STOCKS)].index
    if len(suspect):
        raise ValueError(
            "missing trading session before "
            + ", ".join(f"{d:%Y-%m-%d}" for d in suspect)
            + "; download that day's bhavcopy (it may be a weekend special session)"
        )
    # After a PREV_CLOSE adjustment, close/prev_close is a normal move, so no double count.
    move = (df["close"] / df["prev_close"]).where(prev_close_seen.notna())
    factor = gap * impossible_move_factor(move)
    df["ca_event"] = factor != 1.0
    # Cumulative factor that applies to each row = product of all LATER event factors.
    later = factor.groupby(df["symbol"]).transform(lambda s: s[::-1].cumprod()[::-1].shift(-1).fillna(1.0))
    df["adj"] = later
    for col in ("close", "high", "low"):
        df[f"{col}_adj"] = df[col] * df["adj"]
    df["volume_adj"] = df["volume"] / df["adj"]
    return df


def percentile(series: pd.Series) -> pd.Series:
    return (series.rank(pct=True) * 100).round(1)


def price_metrics(
    df: pd.DataFrame, sectors: dict[str, str], equities: set[str] | None = None
) -> tuple[pd.DataFrame, pd.Timestamp, pd.DataFrame]:
    """equities: listed equity symbols (EQUITY_L). Keeps ETFs and other units out of the ranks."""
    if equities is not None:
        df = df[df["symbol"].isin(equities)]
    df = adjust(df)
    last_date = df["date"].max()
    rows = []
    for symbol, g in df.groupby("symbol", sort=False):
        if g["date"].iloc[-1] != last_date:
            continue  # not traded on the latest session: suspended or delisted
        close = g["close_adj"].to_numpy()
        n = len(close)
        row = {
            "symbol": symbol,
            "series": g["series"].iloc[-1],
            "close": round(float(g["close"].iloc[-1]), 2),
            "days": n,
            "sma50": float(close[-50:].mean()) if n >= 50 else np.nan,
            "sma200": float(close[-200:].mean()) if n >= 200 else np.nan,
            "high_52w": float(g["high_adj"].iloc[-252:].max()),
            "low_52w": float(g["low_adj"].iloc[-252:].min()),
            "deliv_20d": float(g["deliv_pct"].iloc[-20:].mean()),
            "deliv_60d": float(g["deliv_pct"].iloc[-60:].mean()),
            "turnover_cr_20d": float(g["turnover_lacs"].iloc[-20:].mean() / 100),
            "ca_events": int(g["ca_event"].sum()),
        }
        for name, window in WINDOWS.items():
            row[name] = (close[-1] / close[-window - 1] - 1) * 100 if n > window else np.nan
        rows.append(row)
    pm = pd.DataFrame(rows).set_index("symbol")
    pm["above_sma200"] = np.where(pm["sma200"].isna(), np.nan, (pm["close"] > pm["sma200"]).astype(float))
    pm["pct_from_52w_high"] = (pm["close"] / pm["high_52w"] - 1) * 100
    liquid = pm["turnover_cr_20d"] >= MIN_TURNOVER_CR
    pm["rs_6m_pct"] = np.nan
    pm.loc[liquid, "rs_6m_pct"] = percentile(pm.loc[liquid, "ret_6m_pct"])

    pm["sector"] = pm.index.map(sectors)
    sector_stats = (
        pm[liquid & pm["sector"].notna()]
        .groupby("sector")
        .agg(members=("ret_6m_pct", "size"), median_6m=("ret_6m_pct", "median"),
             above_sma200=("above_sma200", "mean"))
    )
    sector_stats = sector_stats[sector_stats["members"] >= MIN_SECTOR_MEMBERS].copy()
    sector_stats["rs_pct"] = percentile(sector_stats["median_6m"])
    pm["industry_rs_pct"] = pm["sector"].map(sector_stats["rs_pct"])
    return pm.round(2), last_date, sector_stats.round(2)
