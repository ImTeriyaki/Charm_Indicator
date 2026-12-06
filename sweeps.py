"""Liquidity sweeps: price pokes past a level where stop orders rest, then closes back inside.

Bearish sweep: price comes up from below a level, a bar's high goes above it, and the bar closes back below it.
Bullish sweep: price comes down from above a level, a bar's low goes below it, and the bar closes back above it.
A bar that closes beyond the level is a breakout, not a sweep. Each level counts once: swept or broken, it is gone.
The newest bar, while still forming, can only show a *possible* sweep; it is confirmed when the bar closes inside.
Swing highs only give bearish sweeps and swing lows bullish ones; the day's named levels (yesterday's high, the
opening range...) can be swept from either side.
After a sweep: "failed" if a bar closes back beyond the level within the next 6 bars, "held" if none does,
"watching" until the 6 bars are in.
"""
import pandas as pd

SWING = 5          # a swing high beats the 5 bars on each side (and becomes a level once those 5 have printed)
HOLD = 6           # bars after a sweep that decide held or failed
MIN_POKE = 0.01    # $: how far past the level a wick must reach
STRONG = 1.5       # volume at least 1.5x the average of the 20 bars before it


def swing_levels(bars, n=SWING):
    """[(price, name, active_from_index)] for each swing high and low in bars (index = row position)."""
    out = []
    h, lo = bars["high"].to_numpy(), bars["low"].to_numpy()
    for i in range(n, len(bars) - n):
        if h[i] > h[i - n:i].max() and h[i] >= h[i + 1:i + n + 1].max():
            out.append((float(h[i]), "Swing high", i + n + 1))
        if lo[i] < lo[i - n:i].min() and lo[i] <= lo[i + 1:i + n + 1].min():
            out.append((float(lo[i]), "Swing low", i + n + 1))
    return out


def detect(bars, levels, forming=False, swing=True):
    """Sweeps in the newest session of `bars`.

    bars: time (New York wall time), open, high, low, close and optionally volume, oldest first; the previous
    session(s) may be included (their swing highs and lows count as levels). levels: [(price, name, active_from)],
    active_from a time (None = all day), e.g. the opening range from 9:45. forming: the last bar is still open.
    Returns a list of dicts, oldest first: time, side ("bearish"/"bullish"), level, name, extreme, poke, poke_pct,
    strong, status ("possible", "watching", "held" or "failed"), also (other levels swept by the same bar).
    """
    if bars is None or len(bars) < 2:
        return []
    bars = bars.reset_index(drop=True)
    day = bars["time"].dt.date.iloc[-1]
    first = int(bars.index[bars["time"].dt.date == day][0])
    vol = bars["volume"] if "volume" in bars else None
    avg = vol.shift(1).rolling(20, min_periods=5).mean() if vol is not None else None

    # (price, name, first bar index it applies to)
    watch = []
    for price, name, start in levels:
        if price is None or pd.isna(price):
            continue
        idx = first if start is None else int(bars.index[bars["time"] >= start][0]) if (bars["time"] >= start).any() \
            else len(bars)
        watch.append([float(price), name, max(idx, first), True, None])
    if swing:  # a swing high is resting buy stops above it: it can only be swept upward (bearish), a low downward
        watch += [[p, name, i, True, "bearish" if name == "Swing high" else "bullish"]
                  for p, name, i in swing_levels(bars)]

    out = []
    close, high, low = bars["close"].to_numpy(), bars["high"].to_numpy(), bars["low"].to_numpy()
    last = len(bars) - 1
    for j in range(max(first, 1), len(bars)):
        live = forming and j == last
        for lv in watch:
            price, name, start, alive, only = lv
            if not alive or j < start:
                continue
            before = close[j - 1]
            if before < price and high[j] >= price + MIN_POKE and close[j] < price:
                side, extreme = "bearish", high[j]
            elif before > price and low[j] <= price - MIN_POKE and close[j] > price:
                side, extreme = "bullish", low[j]
            else:
                side = None
            if side is None or (only and side != only):
                if not live and (before < price) != (close[j] < price):
                    lv[3] = False  # closed through it: a breakout, so no stops left there to sweep
                continue
            if not live:
                lv[3] = False
            poke = abs(extreme - price)
            strong = bool(avg is not None and pd.notna(avg.iloc[j]) and vol.iloc[j] >= STRONG * avg.iloc[j])
            # after a sweep: it fails if one of the next HOLD closed bars closes back beyond the level
            later = close[j + 1:last if forming else last + 1][:HOLD]
            failed = (later > price).any() if side == "bearish" else (later < price).any()
            status = "possible" if live else "failed" if failed else "held" if len(later) == HOLD else "watching"
            out.append(dict(time=bars.at[j, "time"], side=side, level=price, name=name, extreme=float(extreme),
                            poke=float(poke), poke_pct=float(poke / price * 100), strong=strong,
                            status=status))
    # one bar sweeping several levels at once (yesterday's high and a swing high next to it): one sweep, named after
    # the first level (named levels are checked before swings), the others listed in "also"
    keep, seen = [], {}
    for s in out:
        k = (s["time"], s["side"])
        if k in seen:
            also = seen[k].setdefault("also", [])
            if s["name"] != seen[k]["name"] and s["name"] not in also:
                also.append(s["name"])
        else:
            seen[k] = s
            keep.append(s)
    return keep


def fair_value_gaps(bars, min_pct=0.02):
    """Today's fair value gaps in the newest session of closed bars (oldest first), oldest first.

    Bullish: bar i's low is above bar i-2's high (the zone between barely traded on the way up); bearish: bar i's
    high is below bar i-2's low. Later bars that trade back into a gap leave only its untouched part open.
    Gaps under min_pct of price are ignored. Returns dicts: time (the middle bar), side ("bullish"/"bearish"),
    top, bottom (the gap as it formed), open_top, open_bottom (the part still unfilled, None once filled) and
    status ("open", "partly filled" or "filled"), filled_time (the bar that closed it, None while open).
    """
    if bars is None or len(bars) < 3:
        return []
    bars = bars.reset_index(drop=True)
    day = bars["time"].dt.date.iloc[-1]
    hi, lo = bars["high"].to_numpy(), bars["low"].to_numpy()
    out = []
    for i in range(2, len(bars)):
        if bars.at[i - 2, "time"].date() != day:  # all three bars today: the overnight jump is not an FVG
            continue
        if lo[i] > hi[i - 2]:
            side, top, bottom = "bullish", float(lo[i]), float(hi[i - 2])
        elif hi[i] < lo[i - 2]:
            side, top, bottom = "bearish", float(lo[i - 2]), float(hi[i])
        else:
            continue
        if (top - bottom) / bottom * 100 < min_pct:
            continue
        t, b, filled_time = top, bottom, None
        for j in range(i + 1, len(bars)):  # later bars eat into it from the side price comes back from
            if side == "bullish":
                t = min(t, float(lo[j]))
            else:
                b = max(b, float(hi[j]))
            if t <= b:
                filled_time = bars.at[j, "time"]
                break
        filled = t <= b
        out.append(dict(time=bars.at[i - 1, "time"], side=side, top=top, bottom=bottom,
                        open_top=None if filled else t, open_bottom=None if filled else b,
                        status="filled" if filled else "open" if (t, b) == (top, bottom) else "partly filled",
                        filled_time=filled_time))
    return out


def absorption(bars, vol_x=1.5, effort=2.5, n=20):
    """Today's absorption levels in bars (oldest first, with volume), oldest first.

    An absorption bar trades at least vol_x times the usual volume for that time of day (the average of the same bar on
    the earlier days in bars; volume always swells at the open and the close), and its volume against that usual one is
    at least `effort` times its range against the average range of the n bars before it: heavy trading that barely moved
    price, so big resting orders soaked up the other side. (2.5 gives SPY about 2-8 a day on 5-minute bars.)
    After a drop (close below the close 3 bars earlier) buyers absorbed the selling: support at the bar's low; after a
    rise sellers absorbed the buying: resistance at its high; flat: by where it closed in its range.
    Returns dicts: time, side ("support"/"resistance"), level, vol_x (volume / average), range, status ("untested",
    "held" once a later bar traded to the level and closed back, "broken" once one closed beyond it), broken_time.
    """
    if bars is None or len(bars) < 4 or "volume" not in bars:
        return []
    bars = bars.reset_index(drop=True)
    day = bars["time"].dt.date.iloc[-1]
    rng = bars["high"] - bars["low"]
    tod = bars["time"].dt.time
    past = bars[bars["time"].dt.date < day]
    avg_v = tod.map(past.groupby(past["time"].dt.time)["volume"].mean()) if past["time"].dt.date.nunique() >= 3         else bars["volume"].shift(1).rolling(n, min_periods=10).mean()  # under 3 earlier days: the bars before
    avg_r = rng.shift(1).rolling(n, min_periods=10).mean()
    hi, lo, close, vol = (bars[k].to_numpy() for k in ("high", "low", "close", "volume"))
    out = []
    for i in range(3, len(bars)):
        if bars.at[i, "time"].date() != day or not (avg_v.iloc[i] > 0 and avg_r.iloc[i] > 0):  # NaN fails too
            continue
        if vol[i] < vol_x * avg_v.iloc[i] or vol[i] / avg_v.iloc[i] < effort * rng.iloc[i] / avg_r.iloc[i]:
            continue
        move = close[i] - close[i - 3]
        upper = close[i] >= (hi[i] + lo[i]) / 2
        support = move < 0 if move else upper
        level = float(lo[i] if support else hi[i])
        status, broken_time = "untested", None
        for j in range(i + 1, len(bars)):
            if (close[j] < level) if support else (close[j] > level):
                status, broken_time = "broken", bars.at[j, "time"]
                break
            if (lo[j] <= level) if support else (hi[j] >= level):
                status = "held"
        out.append(dict(time=bars.at[i, "time"], side="support" if support else "resistance", level=level,
                        vol_x=float(vol[i] / avg_v.iloc[i]), range=float(rng.iloc[i]), status=status,
                        broken_time=broken_time))
    return out
