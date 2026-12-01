"""Charm Exposure dashboard. Run: streamlit run app.py"""
import datetime as dt
import json
import os
import re
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from streamlit_searchbox import st_searchbox

import charm
import data

NY = ZoneInfo("America/New_York")
GREEN, RED, GOLD, PINK, CYAN = "#16a34a", "#dc2626", "#eab308", "#ec4899", "#06b6d4"

st.set_page_config(page_title="Charm Exposure", layout="wide")


def money(x):
    a = abs(x)
    s = f"${a / 1e9:.2f}B" if a >= 1e9 else f"${a / 1e6:.1f}M" if a >= 1e6 else f"${a / 1e3:.0f}K"
    return ("-" if x < 0 else "+") + s


@st.cache_data(ttl=3600, show_spinner=False)
def expirations(provider, ticker):
    return data.PROVIDERS[provider][0](ticker)


@st.cache_data(ttl=50, show_spinner=False)
def chain(provider, ticker, expiry):
    return data.PROVIDERS[provider][1](ticker, expiry)


@st.cache_data(ttl=50, show_spinner=False)
def bars(ticker):
    return data.intraday_bars(ticker)


# ---------- watchlist (saved next to app.py) ----------
WATCH_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "watchlist.json")


def load_watchlist():
    try:
        with open(WATCH_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return ["SPY", "QQQ", "NVDA"]


def save_watchlist(w):
    with open(WATCH_FILE, "w") as f:
        json.dump(w, f)


def view(t):
    st.session_state.view = t


def toggle_favorite(t):
    w = load_watchlist()
    save_watchlist([x for x in w if x != t] if t in w else w + [t])


@st.cache_data(ttl=86400, show_spinner=False)
def suggest(term):
    """Dropdown options while typing: (label, ticker). The typed text is offered too if it looks like a ticker."""
    term = term.strip()
    if not term:
        return []
    try:
        hits = data.search_symbols(term, limit=8)
    except data.DataError:
        hits = []  # search down: the as-typed option below still works
    opts = [(f"{sym} · {name}", sym) for sym, name in hits]
    t = term.upper()
    if re.fullmatch(r"[A-Z0-9.^-]{1,10}", t) and t not in (sym for sym, _ in hits):
        opts.append((f"{t} · use exactly as typed", t))
    return opts


st_searchbox(suggest, placeholder="Search a ticker or company (e.g. Netflix) to view it",
             key="ticker_search", debounce=300, clear_on_submit=True, submit_function=view)
watch = load_watchlist()
ticker = st.session_state.setdefault("view", (watch or ["SPY"])[0])

# title and favorite star come before the sidebar so they still show if this ticker's data fails to load
h1, h2 = st.columns([5, 1], vertical_alignment="center")
h1.title(f"Charm Exposure: {ticker}")
is_fav = ticker in watch
h2.button("★ Favorited" if is_fav else "☆ Favorite", on_click=toggle_favorite, args=(ticker,),
          type="primary" if is_fav else "secondary", width="stretch",
          help=f"Click to remove {ticker} from favorites" if is_fav else f"Add {ticker} to your favorites")

# ---------- sidebar ----------
with st.sidebar:
    st.header("Favorites")
    if not watch:
        st.caption("No favorites yet. Search a ticker, then click ☆ Favorite.")
    # fixed height scrolls once the list is longer than about 8 tickers
    with st.container(height=360 if len(watch) > 8 else "content", border=False):
        for t in watch:
            c1, c2 = st.columns([4, 1], vertical_alignment="center")
            c1.button(t, key=f"fav_{t}", on_click=view, args=(t,), width="stretch",
                      type="primary" if t == ticker else "secondary")
            c2.button("✕", key=f"del_{t}", on_click=toggle_favorite, args=(t,), help=f"Remove {t} from favorites")
    st.header("Settings")
    provider = st.selectbox("Data source", list(data.PROVIDERS))
    mode = st.radio("Expiration", ["Today (0DTE)", "Next expiration", "Pick a date"])
    try:
        exps = expirations(provider, ticker)
    except Exception as e:
        st.error(str(e))
        st.stop()
    today = dt.datetime.now(NY).date().isoformat()
    if mode == "Pick a date":
        expiry = st.selectbox("Expiration date", exps)
    elif mode == "Today (0DTE)":
        expiry = today if today in exps else None
    else:
        expiry = next((e for e in exps if e > today), None)
    band = st.slider("Show strikes within ± % of price", 1, 20, 5)
    every = st.select_slider("Auto-refresh every (minutes)", [1, 2, 3, 4, 5], value=5)
    rate = st.number_input("Risk-free rate", value=0.04, step=0.005, format="%.3f")

if expiry is None:
    st.info(f"{ticker} has no option expiring today ({today}). Choose **Next expiration** or **Pick a date**.")
    st.stop()


@st.fragment(run_every=dt.timedelta(minutes=every))
def board():
    try:
        df, info = chain(provider, ticker, expiry)
    except Exception as e:
        st.error(str(e))
        return
    S = info["price"]
    now = dt.datetime.now(NY)

    if info["delayed"]:
        st.warning(f"DELAYED DATA ({info['source']}). {info['note']}")
    else:
        st.success(f"LIVE DATA ({info['source']}). {info['note']}")
    st.caption(f"Quote time: {info['as_of'] or 'unknown'} (UTC). Dashboard refreshed {now:%H:%M:%S} New York. "
               "Open interest is reported once a day, as of the previous session's close."
               + (f" Tradytics calls left today: {info['calls_left_today']}." if info["calls_left_today"] else ""))

    # shortcut: assumes a 4:00 p.m. close; on 1:00 p.m. early-close days time left is overstated by 3 hours
    close = dt.datetime.combine(dt.date.fromisoformat(expiry), dt.time(16), NY)
    T = (close - now).total_seconds() / (365 * 86400)
    if T <= 0:
        st.info(f"The {expiry} options have expired. Pick a later expiration.")
        return

    df = df.dropna()
    df = df[(df["iv"] > 0.01) & (df["iv"] < 5) & (df["oi"] > 0) & ((df["strike"] / S - 1).abs() <= band / 100)]
    if df.empty:
        st.info("No contracts with open interest and a usable implied volatility in this strike range.")
        return
    Te = max(T, 300 / (365 * 86400))  # floor: 5 minutes left
    df = charm.add_charm(df, S, Te, rate)

    by = df.pivot_table(index="strike", columns="type", values="exposure", aggfunc="sum", fill_value=0)
    by = by.reindex(columns=["call", "put"], fill_value=0)
    by["net"] = by["call"] + by["put"]
    by["gex"] = df.groupby("strike")["gex"].sum()
    by = by.reset_index()

    hours = T * 365 * 24
    c = st.columns(4)
    c[0].metric(f"{ticker} price", f"${S:,.2f}")
    c[1].metric("Calls: charm exposure", money(by["call"].sum()))
    c[2].metric("Puts: charm exposure", money(by["put"].sum()))
    c[3].metric("Total (calls + puts)", money(by["net"].sum()))
    st.caption(f"Expiration {expiry}: {hours:,.1f} hours left. Each figure is the change in delta, in dollars of "
               "stock, if one calendar day passes with price and IV unchanged.")

    # ---------- Anchor: strike with the heaviest dealer gamma (Trade Echo's definition) ----------
    anchor = by.loc[by["gex"].abs().idxmax()]
    step = by["strike"].diff().min()
    step = 1 if pd.isna(step) else step
    charm_peak = by.loc[by["net"].abs().idxmax(), "strike"]
    stacked = abs(charm_peak - anchor["strike"]) <= step * 1.01
    # Magnet: strongest POSITIVE gamma, where dealer hedging pulls price in (shown even when the Anchor repels)
    magnet = by.loc[by["gex"].idxmax()] if by["gex"].max() > 0 else None
    st.subheader("Anchor, Magnet and Flip")
    a = st.columns(4)
    if magnet is None:
        a[3].metric("Magnet (most + gamma)", "None", "no positive-gamma strike in range", delta_color="off",
                    delta_arrow="off")
    else:
        a[3].metric("Magnet (most + gamma)", f"{magnet['strike']:g}",
                    "same as Anchor" if magnet["strike"] == anchor["strike"]
                    else f"{(magnet['strike'] / S - 1) * 100:+.2f}% from price, {money(magnet['gex'])}",
                    delta_color="off", delta_arrow="off")
    a[0].metric("Anchor strike (heaviest gamma)", f"{anchor['strike']:g}",
                f"{(anchor['strike'] / S - 1) * 100:+.2f}% from price", delta_color="off", delta_arrow="off")
    a[1].metric("Anchor type", "Magnet" if anchor["gex"] > 0 else "Repel",
                f"{'positive' if anchor['gex'] > 0 else 'negative'} gamma, {money(anchor['gex'])} per 1% move",
                delta_color="off", delta_arrow="off")
    a[2].metric("Charm stacked at Anchor", "Yes" if stacked else "No",
                f"strongest charm at {charm_peak:g}", delta_color="off", delta_arrow="off")
    if anchor["gex"] > 0 and stacked:
        st.success("Strongest pin read: positive-gamma Anchor with the heaviest charm on it. Price tends to drift "
                   "back toward the Anchor; breakouts away from it often stall.")
    elif anchor["gex"] > 0:
        st.info("Positive-gamma Anchor: a magnet, but charm is strongest elsewhere, so conviction is lower.")
    else:
        st.warning("Negative-gamma Anchor: not a pin. Dealer hedging can push price away from it or speed moves "
                   "through it.")

    # ---------- Flip: price where total dealer gamma changes sign ----------
    flip = charm.gamma_flip(df, S, Te, rate, S * (1 - band / 100), S * (1 + band / 100))
    gex_now = by["gex"].sum()
    f = st.columns(4)
    f[0].metric("Flip (gamma changes sign)", "None in range" if flip is None else f"{flip:,.2f}",
                None if flip is None else f"{(flip / S - 1) * 100:+.2f}% from price", delta_color="off",
                delta_arrow="off")
    f[1].metric("Price vs Flip", "-" if flip is None else ("Above" if S > flip else "Below"),
                f"total gamma now {money(gex_now)}", delta_color="off", delta_arrow="off")
    if gex_now > 0:
        f[2].markdown("**Calm zone (positive gamma).** Dealers trade against moves: dips get bought, rips get "
                      "sold. Moves tend to be slower and fade back.")
    else:
        f[2].markdown("**Fast zone (negative gamma).** Dealers trade with moves: drops get sold, rallies get "
                      "bought. Moves tend to run further and faster.")

    top_pos = by.loc[by["net"].idxmax()] if by["net"].max() > 0 else None
    top_neg = by.loc[by["net"].idxmin()] if by["net"].min() < 0 else None
    levels = [(S, "Price", "#6b7280"), (anchor["strike"], f"ANCHOR {anchor['strike']:g}", GOLD)]
    if magnet is not None and magnet["strike"] != anchor["strike"]:
        levels.append((magnet["strike"], f"MAGNET {magnet['strike']:g}", PINK))
    if flip is not None:
        levels.append((flip, f"FLIP {flip:,.2f}", CYAN))
    key_lines = pd.DataFrame([lv for lv in levels if lv[2] in (GOLD, PINK, CYAN)], columns=["y", "label", "color"])
    if top_pos is not None:
        levels.append((top_pos["strike"], f"Top + charm {top_pos['strike']:g}", GREEN))
    if top_neg is not None:
        levels.append((top_neg["strike"], f"Top - charm {top_neg['strike']:g}", RED))

    # ---------- charm by strike ----------
    st.subheader("Charm exposure by strike")
    cols = st.columns(3)
    for col, key, title in zip(cols, ["call", "put", "net"], ["Calls", "Puts", "Total (calls + puts)"]):
        d = by[["strike", key]].rename(columns={key: "exposure"}).assign(zero=0.0)
        d["sign"] = d["exposure"].map(lambda v: "Positive" if v >= 0 else "Negative")
        d["label"] = d["exposure"].map(money)
        bars_ = alt.Chart(d).mark_rule(strokeWidth=5).encode(
            y=alt.Y("strike:Q", title="Strike", scale=alt.Scale(zero=False)),
            x=alt.X("zero:Q", title="$ delta change per day"),
            x2="exposure:Q",
            color=alt.Color("sign:N", scale=alt.Scale(domain=["Positive", "Negative"], range=[GREEN, RED]),
                            legend=None),
            tooltip=[alt.Tooltip("strike:Q"), alt.Tooltip("label:N", title="Charm exposure")])
        price = alt.Chart(pd.DataFrame({"y": [S]})).mark_rule(strokeDash=[4, 3], color="#6b7280").encode(y="y:Q")
        anc = alt.Chart(key_lines).mark_rule(strokeWidth=2).encode(y="y:Q", color=alt.Color("color:N", scale=None))
        col.markdown(f"**{title}**")
        col.altair_chart((bars_ + price + anc).properties(height=520), width="stretch")
    st.caption("Green = positive, red = negative. Dashed grey line = current price. Gold line = Anchor. "
               "Pink line = Magnet. Cyan line = Flip.")

    # ---------- price chart with levels ----------
    st.subheader("Price with the Anchor, Magnet, Flip, charm levels and your 15-minute opening range")
    try:
        px = bars(ticker)
    except Exception as e:
        px = pd.DataFrame()
        st.warning(f"Price chart unavailable: {e}")
    if not px.empty:
        day = px["time"].dt.date.max()
        px = px[px["time"].dt.date == day]
        orb = px[(px["time"].dt.time >= dt.time(9, 30)) & (px["time"].dt.time < dt.time(9, 45))]
        if not orb.empty:
            levels += [(orb["high"].max(), f"OR high {orb['high'].max():.2f}", "#2563eb"),
                       (orb["low"].min(), f"OR low {orb['low'].min():.2f}", "#2563eb")]
        lv = pd.DataFrame(levels, columns=["y", "label", "color"])
        px = px.assign(time=px["time"].dt.tz_localize(None))  # keep New York wall time; charts convert aware times to the PC's zone
        line = alt.Chart(px).mark_line(color="#f59e0b", strokeWidth=2).encode(
            x=alt.X("time:T", title=f"{day} (New York, 5-min bars, Yahoo, delayed)"),
            y=alt.Y("close:Q", title="Price", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("time:T", format="%H:%M"), "close:Q"])
        rules = alt.Chart(lv).mark_rule(strokeDash=[6, 4]).encode(
            y="y:Q", color=alt.Color("color:N", scale=None))
        text = alt.Chart(lv).mark_text(align="left", dx=4, dy=-6).encode(
            y="y:Q", x=alt.value(4), text="label:N", color=alt.Color("color:N", scale=None))
        st.altair_chart((line + rules + text).properties(height=380), width="stretch")

    # ---------- table ----------
    with st.expander("Strikes with the largest charm exposure"):
        t = by.reindex(by["net"].abs().sort_values(ascending=False).index).head(15)
        st.dataframe(t.assign(**{k: t[k].map(money) for k in ["call", "put", "net", "gex"]})
                     .rename(columns={"strike": "Strike", "call": "Calls charm", "put": "Puts charm",
                                      "net": "Total charm", "gex": "Gamma (per 1%)"}),
                     hide_index=True, width="stretch")


board()

with st.expander("How to read this dashboard (start here)", expanded=False):
    st.markdown("""
**What is charm?** An option's *delta* is how much its price moves when the stock moves $1. Delta also changes
just because time passes, even if the stock stands still. **Charm** is that change, measured here **per
calendar day**.

**How it's calculated.** For each contract: Black-Scholes delta now, and delta with less time left (same stock
price, same implied volatility). The difference, scaled to one day, is charm. Then
**charm exposure = charm × open interest × 100 × stock price**, which is dollars of stock-equivalent delta.

**Sign convention: read this.** Every number is shown **from the point of view of someone who owns (is long)
those options**.
- **Positive (green):** as time passes, holders' options act *more long* the stock (calls going in the money, or
  puts drifting out of the money).
- **Negative (red):** as time passes, holders' options act *less long / more short* the stock.

Whoever sold those options holds the **opposite** sign. Many traders assume market makers are the sellers and
flip the sign to get "dealer charm". **This dashboard does not do that:** open interest only counts contracts
that exist. It does **not** say who bought and who sold, so it can't tell whether dealers are long or short.

**Charm gets much bigger near expiration.** On 0DTE options the per-day figure is a rate: with 2 hours left, the
real change by the close is about 2/24 of the number shown.

**Using it with a 15-minute opening-range breakout.** The price chart marks your opening range (9:30-9:45 high
and low) and the strikes with the largest positive and negative charm. Large charm strikes show where hedging
flows *may* concentrate as the day goes on. Use them as context for targets or obstacles, not as an entry signal.

**The Anchor (gold line).** The strike with the most dealer *gamma* for this expiration. Gamma is how fast delta
changes when price moves. Like Trade Echo, it assumes dealers are **long calls and short puts** (calls count +,
puts count -). That's a common assumption, not something open interest proves.
- **Magnet (+ gamma):** dealers hedge *against* moves (sell rips, buy dips), so price tends to **pin** near the
  Anchor. Fades toward the Anchor work better; breakouts away from it often stall.
- **Repel (- gamma):** dealers hedge *with* moves, so price can be **pushed away** or run through fast. Breakouts
  tend to follow through.
- **Lose the Anchor:** if price breaks through a magnet Anchor and holds, the pull can turn into a push away.
- **Charm stacked at Anchor = Yes:** the strongest charm sits on the Anchor. That's the highest-conviction pin
  read, especially in the afternoon. **No** means the two lenses disagree: lower conviction, tighter targets.

**The Magnet (pink line).** The strike with the most *positive* dealer gamma. Around it, dealers hedge against
the move (sell as price rises into it, buy as it falls into it), which tends to **pull price toward it and slow it
down there**. It uses the same dealer assumption as the Anchor. The Anchor is the *biggest* gamma of either sign.
The Magnet is the biggest *positive* one, so it still shows when the Anchor is a Repel. When both are the same
strike, only the gold Anchor line is drawn.
- The pull is strongest when price is **near** the Magnet. A Magnet far from price matters less.
- It describes a hedging *tendency*, not a promise. News and heavy volume override it.

**The Flip (cyan line).** The price where *total* dealer gamma changes from negative to positive. It's found by
re-pricing every option at different stock prices (same IV and time) and finding where the total crosses zero.
It changes **how** price moves, not **which way**:
- **Price above the Flip (calm zone, + gamma):** dealers buy dips and sell rips, so moves are slower and tend to
  fade back. Fading extremes works better; breakouts often stall.
- **Price below the Flip (fast zone, - gamma):** dealers sell drops and buy rallies, so moves run further and
  faster. Breakouts and breakdowns tend to follow through.
- **Crossing the Flip:** a drop that falls *below* the Flip can speed up. A rally back *above* it tends to calm
  down. It is not a reversal signal by itself.
- "None in range" means gamma has the same sign across the whole strike range you're showing.

**Anchor, Magnet and Flip with your opening-range breakout.** An ORB that breaks *toward* the Magnet (or a
magnet Anchor) has a natural target. An ORB that breaks *away* from a strong Magnet, especially with charm stacked
on it, is more likely to stall and drift back. A repel Anchor is friendlier to breakouts. Breakouts **below the
Flip** tend to follow through more than breakouts **above** it.

**Limits.** Black-Scholes with no dividends. Open interest is from yesterday's close. Yahoo data is delayed about
15 minutes. This is an educational tool, not financial advice.
""")
