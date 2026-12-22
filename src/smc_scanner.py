
import pandas as pd
from pathlib import Path

PAIRS = ["GBPUSD", "EURUSD", "USDJPY", "AUDUSD", "USDCAD"]

def pip_size(pair):
    return 0.01 if "JPY" in pair else 0.0001

def load_ohlc(path):
    df = pd.read_csv(path)
    cols = {str(c).strip().lower(): c for c in df.columns}

    time_col = next(
        (cols[x] for x in ["datetime", "timestamp", "date", "time"]
         if x in cols), None
    )
    if time_col is None:
        time_col = df.columns[0]

    rename = {}
    for c in ["open", "high", "low", "close"]:
        if c not in cols:
            raise ValueError(f"Missing OHLC column: {c}")
        rename[cols[c]] = c.capitalize()

    df = df.rename(columns=rename)
    df["Time"] = pd.to_datetime(df[time_col], utc=True, errors="coerce")
    df = df.dropna(subset=["Time", "Open", "High", "Low", "Close"])
    df = df.sort_values("Time").drop_duplicates("Time", keep="last")
    return df.reset_index(drop=True)

def confirmed_pivots(df, left=3, right=3):
    highs, lows = [], []
    h, l = df["High"].tolist(), df["Low"].tolist()

    for i in range(left, len(df)-right):
        wh = h[i-left:i+right+1]
        wl = l[i-left:i+right+1]

        if h[i] == max(wh) and wh.count(h[i]) == 1:
            highs.append({
                "index": i, "confirm": i+right, "price": h[i]
            })

        if l[i] == min(wl) and wl.count(l[i]) == 1:
            lows.append({
                "index": i, "confirm": i+right, "price": l[i]
            })

    return highs, lows

def liquidity_levels(highs, lows, tolerance):
    levels = []

    for pivots, kind in [(lows, "EQUAL_LOW"), (highs, "EQUAL_HIGH")]:
        for a in range(len(pivots)):
            for b in range(a+1, len(pivots)):
                p1, p2 = pivots[a], pivots[b]
                if abs(p1["price"] - p2["price"]) <= tolerance:
                    levels.append({
                        "type": kind,
                        "price": (p1["price"] + p2["price"]) / 2,
                        "confirm": max(p1["confirm"], p2["confirm"]),
                        "priority": 1
                    })

    for p in lows:
        levels.append({
            "type": "SWING_LOW", "price": p["price"],
            "confirm": p["confirm"], "priority": 2
        })

    for p in highs:
        levels.append({
            "type": "SWING_HIGH", "price": p["price"],
            "confirm": p["confirm"], "priority": 2
        })

    return levels

def find_fvgs(df, pair, min_fvg_pips):
    pip = pip_size(pair)
    found = []

    for i in range(2, len(df)):
        c1_high = df.at[i-2, "High"]
        c1_low = df.at[i-2, "Low"]
        c2_high = df.at[i-1, "High"]
        c2_low = df.at[i-1, "Low"]
        c3_close = df.at[i, "Close"]

        close_inside = c2_low <= c3_close <= c2_high
        if not close_inside:
            continue

        if df.at[i, "Low"] > c1_high:
            bottom, top = c1_high, df.at[i, "Low"]
            direction = "BUY"
        elif df.at[i, "High"] < c1_low:
            bottom, top = df.at[i, "High"], c1_low
            direction = "SELL"
        else:
            continue

        if (top-bottom)/pip < min_fvg_pips:
            continue

        found.append({
            "index": i, "time": df.at[i, "Time"],
            "direction": direction,
            "bottom": bottom, "top": top,
            "midpoint": (bottom+top)/2
        })

    return found

def scan_pair(df, pair, cfg):
    pip = pip_size(pair)
    left, right = cfg["left_pivot"], cfg["right_pivot"]
    baseline = pd.Timestamp(cfg["baseline_utc"])
    if baseline.tzinfo is None:
        baseline = baseline.tz_localize("UTC")

    highs, lows = confirmed_pivots(df, left, right)
    levels = liquidity_levels(
        highs, lows, cfg["equal_tolerance_pips"]*pip
    )
    fvgs = find_fvgs(df, pair, cfg["min_fvg_pips"])

    results = []

    for fvg in fvgs:
        i = fvg["index"]
        if fvg["time"] <= baseline:
            continue

        direction = fvg["direction"]
        bottom, top = fvg["bottom"], fvg["top"]

        prior = lows if direction == "BUY" else highs
        structural = [
            p for p in prior
            if p["index"] < i and p["confirm"] < i
        ]
        if not structural:
            continue

        swing = max(structural, key=lambda x: x["index"])
        structural_price = swing["price"]

        end = min(len(df), i + cfg["max_wait_candles"] + 1)
        bos_idx = None
        invalid = False

        for j in range(i+1, end):
            row = df.iloc[j]
            if direction == "BUY" and row.Low < bottom:
                invalid = True
                break
            if direction == "SELL" and row.High > top:
                invalid = True
                break

            if direction == "BUY" and row.Close > structural_price:
                bos_idx = j
                break
            if direction == "SELL" and row.Close < structural_price:
                bos_idx = j
                break

        if invalid or bos_idx is None:
            continue

        wanted = ("EQUAL_LOW", "SWING_LOW") if direction == "BUY" \
                 else ("EQUAL_HIGH", "SWING_HIGH")

        sweep_idx, selected = None, None

        for j in range(bos_idx+1, end):
            row = df.iloc[j]

            if direction == "BUY" and row.Low < bottom:
                break
            if direction == "SELL" and row.High > top:
                break

            candidates = [
                x for x in levels
                if x["type"] in wanted and x["confirm"] < j
                and x["priority"] == 1
            ]
            candidates += [
                x for x in levels
                if x["type"] in wanted and x["confirm"] < j
                and x["priority"] == 2
            ]

            for level in sorted(candidates, key=lambda x: x["priority"]):
                swept = (
                    row.Low < level["price"] and row.Close > level["price"]
                    if direction == "BUY"
                    else row.High > level["price"] and row.Close < level["price"]
                )
                if swept:
                    sweep_idx, selected = j, level
                    break

            if sweep_idx is not None:
                break

        if sweep_idx is None:
            continue

        status = "WAITING_FOR_50_PERCENT"
        entry_idx = None

        for j in range(sweep_idx+1, end):
            row = df.iloc[j]

            if direction == "BUY" and row.Low < bottom:
                status = "INVALIDATED"
                break
            if direction == "SELL" and row.High > top:
                status = "INVALIDATED"
                break

            touched = (
                row.Low <= fvg["midpoint"]
                if direction == "BUY"
                else row.High >= fvg["midpoint"]
            )
            if touched:
                entry_idx = j
                status = "ENTRY_50"
                break

        results.append({
            "pair": pair,
            "direction": direction,
            "fvg_time": fvg["time"],
            "fvg_bottom": bottom,
            "fvg_top": top,
            "midpoint": fvg["midpoint"],
            "structural_level": structural_price,
            "bos_time": df.at[bos_idx, "Time"],
            "sweep_time": df.at[sweep_idx, "Time"],
            "liquidity_type": selected["type"],
            "liquidity_price": selected["price"],
            "entry_time": df.at[entry_idx, "Time"] if entry_idx is not None else None,
            "status": status
        })

    return results
