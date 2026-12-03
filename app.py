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
import live

NY = ZoneInfo("America/New_York")
GREEN, RED, GOLD, PINK, CYAN = "#16a34a", "#dc2626", "#eab308", "#ec4899", "#06b6d4"
WALL, PREV, PRE = "#a855f7", "#0ea5e9", "#f97316"  # Call/Put Wall, yesterday's levels, pre-market levels
HERE = os.path.dirname(os.path.abspath(__file__))

st.set_page_config(page_title="Charm Exposure", layout="wide")
# Phone screens: Streamlit stacks every column, so keep favorites rows and the title row on one line,
# show numbers two per row, and shrink the biggest text.
st.html("""<style>
/* favorites: slim rows and a small ticker button */
[class*="st-key-favrow_"] { padding: 0.3rem 0.6rem !important; }
[class*="st-key-favrow_"] button { min-height: 1.8rem; padding: 0.1rem 0.75rem; }
@media (max-width: 640px) {
  h1 { font-size: 1.6rem !important; }
  [data-testid="stMetricValue"] { font-size: 1.35rem !important; }
  .st-key-hdr [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
  .st-key-hdr [data-testid="stColumn"] { min-width: 0 !important; }
  [class*="st-key-mgrid"] [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; }
  [class*="st-key-mgrid"] [data-testid="stColumn"] {
    min-width: calc(50% - 0.5rem) !important; flex: 1 1 calc(50% - 0.5rem) !important; }
}
</style>""")
# phones get the compact layout by default (one charm chart at a time, shorter charts); a sidebar switch overrides it
IS_PHONE = bool(re.search(r"Mobi|Android|iPhone", st.context.headers.get("User-Agent", "")))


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


@st.cache_data(ttl=120, show_spinner=False)
def day_levels(ticker):
    try:
        return data.day_levels(ticker)
    except Exception:
        return {}


@st.cache_data(ttl=50, show_spinner=False)
def quotes(symbols):
    return data.quotes(symbols)


def load_json(name, default):
    try:
        with open(os.path.join(HERE, name)) as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def save_json(name, value):
    with open(os.path.join(HERE, name), "w") as f:
        json.dump(value, f)


# ---------- favorites (watchlist.json) ----------
def load_watchlist():
    return load_json("watchlist.json", ["SPY", "QQQ", "NVDA"])


def view(t):
    st.session_state.view = t


def toggle_favorite(t):
    w = load_watchlist()
    save_json("watchlist.json", [x for x in w if x != t] if t in w else w + [t])


def fav_view(t):  # buttons inside the auto-refresh fragment: ask for a full-page rerun so the title updates too
    view(t)
    st.session_state.full_rerun = True


def fav_remove(t):
    toggle_favorite(t)
    st.session_state.full_rerun = True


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
    if re.fullmatch(r"[A-Z0-9.^:-]{1,20}", t) and t not in (sym for sym, _ in hits):
        opts.append((f"{t} · use exactly as typed", t))
    return opts


# ---------- layout (layout.json): which widgets, in what order, how wide ----------
WIDGETS = {
    "summary": "Price and charm totals",
    "favorites": "Favorites",
    "live": "Live price (Finnhub)",
    "price": "Price chart with levels",
    "levels": "Anchor, Magnet and Flip",
    "sr": "Support and resistance",
    "charm": "Charm exposure by strike",
    "table": "Largest charm strikes",
    "guide": "How to read this dashboard",
}
SIZES = {"Small": 4, "Medium": 6, "Large": 8, "Full": 12}  # out of 12 columns per row
DEFAULT_LAYOUT = [("summary", "Full"), ("favorites", "Small"), ("live", "Large"), ("price", "Full"),
                  ("levels", "Full"), ("sr", "Full"), ("charm", "Full"), ("table", "Medium"), ("guide", "Medium")]


def load_layout():
    items = [it for it in load_json("layout.json", []) if it.get("id") in WIDGETS and it.get("size") in SIZES]
    have = {it["id"] for it in items}
    return items + [{"id": i, "size": s, "show": True} for i, s in DEFAULT_LAYOUT if i not in have]


def move_widget(i, step):
    items = load_layout()
    items[i], items[i + step] = items[i + step], items[i]
    save_json("layout.json", items)


def set_widget(wid, field):
    items = load_layout()
    for it in items:
        if it["id"] == wid:
            it[field] = st.session_state[f"{field}_{wid}"]
    save_json("layout.json", items)


def reset_layout():
    save_json("layout.json", [])
    for k in [k for k in st.session_state if k.startswith(("show_", "size_"))]:
        del st.session_state[k]


def pack(items):
    """Fill rows left to right; a widget that doesn't fit in what's left of the row starts a new row."""
    row, used = [], 0
    for it in items:
        w = SIZES[it["size"]]
        if row and used + w > 12:
            yield row
            row, used = [], 0
        row.append(it)
        used += w
    if row:
        yield row


# ---------- page header ----------
st_searchbox(suggest, placeholder="Search a ticker or company (e.g. Netflix) to view it",
             key="ticker_search", debounce=300, clear_on_submit=True, submit_function=view)
watch = load_watchlist()
ticker = st.session_state.setdefault("view", (watch or ["SPY"])[0])

compact = st.session_state.get("compact", IS_PHONE)
h1, h2 = st.container(key="hdr").columns([5, 1], vertical_alignment="center")
h1.title(f"{ticker} · Charm" if compact else f"Charm Exposure: {ticker}")
is_fav = ticker in watch
h2.button(("★" if is_fav else "☆") if compact else ("★ Favorited" if is_fav else "☆ Favorite"),
          on_click=toggle_favorite, args=(ticker,),
          type="primary" if is_fav else "secondary", width="stretch",
          help=f"Click to remove {ticker} from favorites" if is_fav else f"Add {ticker} to your favorites")

@st.dialog("Customize layout", width="large", on_dismiss="rerun")
def layout_dialog():
    st.caption("Tick to show a widget, pick its width, and use the arrows to move it up or down the page. Widgets "
               "fill each row left to right: Small = 1/3 of a row, Medium = 1/2, Large = 2/3, Full = whole row.")
    items = load_layout()
    for i, it in enumerate(items):
        wid = it["id"]
        c1, c2, c3, c4 = st.columns([5, 3, 1, 1], vertical_alignment="center")
        c1.checkbox(WIDGETS[wid], value=it["show"], key=f"show_{wid}", on_change=set_widget, args=(wid, "show"))
        c2.selectbox("Size", list(SIZES), index=list(SIZES).index(it["size"]), key=f"size_{wid}",
                     on_change=set_widget, args=(wid, "size"), label_visibility="collapsed")
        c3.button("↑", key=f"up_{wid}", on_click=move_widget, args=(i, -1), disabled=i == 0,
                  help="Move up")
        c4.button("↓", key=f"dn_{wid}", on_click=move_widget, args=(i, 1), disabled=i == len(items) - 1,
                  help="Move down")
    b1, b2 = st.columns(2)
    b1.button("Reset to default layout", on_click=reset_layout, width="stretch")
    if b2.button("Done", type="primary", width="stretch"):
        st.rerun()


# ---------- sidebar ----------
layout = load_layout()
with st.sidebar:
    if st.button("Customize layout", icon=":material/dashboard_customize:", width="stretch"):
        layout_dialog()
    st.toggle("Phone layout", value=IS_PHONE, key="compact",
              help="One charm chart at a time and shorter charts. Turns on by itself on phones.")

    st.header("Settings")
    # Yahoo by default so opening the page doesn't spend Tradytics' 50 calls a day
    provider = st.selectbox("Data source", list(data.PROVIDERS),
                            index=list(data.PROVIDERS).index("Yahoo Finance (free, delayed)"))
    mode = st.radio("Expiration", ["Today (0DTE)", "Next expiration", "Pick a date"])
    try:
        exps, exp_error = expirations(provider, ticker), None
    except Exception as e:
        exps, exp_error = [], str(e)
    today = dt.datetime.now(NY).date().isoformat()
    if mode == "Pick a date":
        # shortcut: st.date_input can't grey out non-expiration days, so a picked day snaps to the next expiration
        dates = [dt.date.fromisoformat(e) for e in exps]
        picked = st.date_input("Expiration date", value=dates[0] if dates else None,
                               min_value=dates[0] if dates else None, max_value=dates[-1] if dates else None,
                               format="MM/DD/YYYY", disabled=not dates)
        expiry = next((e for e in exps if picked and e >= picked.isoformat()), None)
        if expiry and expiry != picked.isoformat():
            st.caption(f"No options expire on {picked:%b %d}. Showing the next expiration, "
                       f"{dt.date.fromisoformat(expiry):%a %b %d}.")
    elif mode == "Today (0DTE)":
        expiry = today if today in exps else None
    else:
        expiry = next((e for e in exps if e > today), None)
    band = st.slider("Show strikes within ± % of price", 1, 20, 5)
    every = st.select_slider("Auto-refresh every (minutes)", [1, 2, 3, 4, 5], value=5)
    rate = st.number_input("Risk-free rate", value=0.04, step=0.005, format="%.3f")


# ---------- data for the data widgets ----------
def build():
    """Everything the data widgets need, or {"msg": (kind, text)} when there is nothing to show."""
    c = {}
    if exp_error:
        return {"msg": ("error", exp_error)}
    if expiry is None:
        return {"msg": ("info", f"{ticker} has no option expiring today ({today}). "
                                "Choose **Next expiration** or **Pick a date** in the sidebar.")}
    try:
        df, info = chain(provider, ticker, expiry)
    except Exception as e:
        return {"msg": ("error", str(e))}
    c["info"] = info
    S = c["S"] = info["price"]
    now = dt.datetime.now(NY)
    # shortcut: assumes a 4:00 p.m. close; on 1:00 p.m. early-close days time left is overstated by 3 hours
    close = dt.datetime.combine(dt.date.fromisoformat(expiry), dt.time(16), NY)
    T = (close - now).total_seconds() / (365 * 86400)
    if T <= 0:
        return {**c, "msg": ("info", f"The {expiry} options have expired. Pick a later expiration.")}
    df = df.dropna()
    if df["oi"].sum() == 0:
        return {**c, "msg": ("info", f"{info['source']} shows open interest as 0 for every {ticker} {expiry} "
                                     "contract (Yahoo resets it overnight and refills it around the open). Charm, "
                                     "Anchor, Magnet and Flip need open interest: switch the data source to "
                                     "Tradytics, or try again after 9:30 a.m. New York.")}
    df = df[(df["iv"] > 0.01) & (df["iv"] < 5) & (df["oi"] > 0) & ((df["strike"] / S - 1).abs() <= band / 100)]
    if df.empty:
        return {**c, "msg": ("info", "No contracts with open interest and a usable implied volatility in this "
                                     "strike range.")}
    Te = max(T, 300 / (365 * 86400))  # floor: 5 minutes left
    df = charm.add_charm(df, S, Te, rate)

    by = df.pivot_table(index="strike", columns="type", values="exposure", aggfunc="sum", fill_value=0)
    by = by.reindex(columns=["call", "put"], fill_value=0)
    by["net"] = by["call"] + by["put"]
    by["gex"] = df.groupby("strike")["gex"].sum()
    by = c["by"] = by.reset_index()
    c["hours"] = T * 365 * 24

    # Anchor: heaviest dealer gamma (Trade Echo's definition). Magnet: most POSITIVE gamma.
    anchor = c["anchor"] = by.loc[by["gex"].abs().idxmax()]
    step = by["strike"].diff().min()
    step = 1 if pd.isna(step) else step
    c["charm_peak"] = by.loc[by["net"].abs().idxmax(), "strike"]
    c["stacked"] = abs(c["charm_peak"] - anchor["strike"]) <= step * 1.01
    magnet = c["magnet"] = by.loc[by["gex"].idxmax()] if by["gex"].max() > 0 else None
    # Flip: price where total dealer gamma changes sign
    flip = c["flip"] = charm.gamma_flip(df, S, Te, rate, S * (1 - band / 100), S * (1 + band / 100))
    c["gex_now"] = by["gex"].sum()
    # Walls: most call gamma at or above price (resistance), most put gamma at or below price (support)
    g = df.groupby(["type", "strike"])["gex"].sum()
    calls_up = g.get("call", pd.Series(dtype=float)).loc[lambda s: (s.index >= S) & (s > 0)]
    puts_dn = g.get("put", pd.Series(dtype=float)).loc[lambda s: (s.index <= S) & (s < 0)]
    c["call_wall"] = calls_up.idxmax() if not calls_up.empty else None
    c["put_wall"] = puts_dn.idxmin() if not puts_dn.empty else None

    levels = [(S, "Price", "#6b7280"), (anchor["strike"], f"ANCHOR {anchor['strike']:g}", GOLD)]
    if magnet is not None and magnet["strike"] != anchor["strike"]:
        levels.append((magnet["strike"], f"MAGNET {magnet['strike']:g}", PINK))
    if flip is not None:
        levels.append((flip, f"FLIP {flip:,.2f}", CYAN))
    if c["call_wall"] is not None:
        levels.append((c["call_wall"], f"CALL WALL {c['call_wall']:g}", WALL))
    if c["put_wall"] is not None:
        levels.append((c["put_wall"], f"PUT WALL {c['put_wall']:g}", WALL))
    c["key_lines"] = pd.DataFrame([lv for lv in levels if lv[2] in (GOLD, PINK, CYAN, WALL)],
                                  columns=["y", "label", "color"])
    if by["net"].max() > 0:
        k = by.loc[by["net"].idxmax(), "strike"]
        levels.append((k, f"Top + charm {k:g}", GREEN))
    if by["net"].min() < 0:
        k = by.loc[by["net"].idxmin(), "strike"]
        levels.append((k, f"Top - charm {k:g}", RED))
    c["levels"] = levels
    return c


def metric_grid(items, width, key):
    """items: (label, value, note). More per row in wide widgets, fewer in narrow ones; two per row on phones."""
    n = min(4 if width >= 8 else 2 if width >= 6 else 1, len(items))
    with st.container(key=f"mgrid_{key}"):
        for start in range(0, len(items), n):
            for col, (label, value, note) in zip(st.columns(n), items[start:start + n]):
                col.metric(label, value, note, delta_color="off", delta_arrow="off")


def no_data(c):
    st.caption("No data to show. See the message above.")


# ---------- widgets: each draws itself inside its own box ----------
def w_summary(c, width):
    if "by" not in c:
        return no_data(c)
    by = c["by"]
    metric_grid([(f"{ticker} price", f"${c['S']:,.2f}", None),
                 ("Calls: charm exposure", money(by["call"].sum()), None),
                 ("Puts: charm exposure", money(by["put"].sum()), None),
                 ("Total (calls + puts)", money(by["net"].sum()), None)], width, "summary")
    st.caption(f"Expiration {expiry}: {c['hours']:,.1f} hours left. Each charm figure is the change in delta, in "
               "dollars of stock, if one calendar day passes with price and IV unchanged.")


def w_levels(c, width):
    if "by" not in c:
        return no_data(c)
    S, anchor, magnet, flip = c["S"], c["anchor"], c["magnet"], c["flip"]
    pct = lambda x: f"{(x / S - 1) * 100:+.2f}% from price"
    items = [("Anchor (heaviest gamma)", f"{anchor['strike']:g}", pct(anchor["strike"])),
             ("Anchor type", "Magnet" if anchor["gex"] > 0 else "Repel",
              f"{'positive' if anchor['gex'] > 0 else 'negative'} gamma, {money(anchor['gex'])} per 1% move"),
             ("Charm stacked at Anchor", "Yes" if c["stacked"] else "No", f"strongest charm at {c['charm_peak']:g}")]
    if magnet is None:
        items.append(("Magnet (most + gamma)", "None", "no positive-gamma strike in range"))
    else:
        items.append(("Magnet (most + gamma)", f"{magnet['strike']:g}",
                      "same as Anchor" if magnet["strike"] == anchor["strike"]
                      else f"{pct(magnet['strike'])}, {money(magnet['gex'])}"))
    items += [("Flip (gamma changes sign)", "None in range" if flip is None else f"{flip:,.2f}",
               None if flip is None else pct(flip)),
              ("Price vs Flip", "-" if flip is None else ("Above" if S > flip else "Below"),
               f"total gamma now {money(c['gex_now'])}")]
    metric_grid(items, width, "levels")
    if anchor["gex"] > 0 and c["stacked"]:
        st.success("Strongest pin read: positive-gamma Anchor with the heaviest charm on it. Price tends to drift "
                   "back toward the Anchor; breakouts away from it often stall.")
    elif anchor["gex"] > 0:
        st.info("Positive-gamma Anchor: a magnet, but charm is strongest elsewhere, so conviction is lower.")
    else:
        st.warning("Negative-gamma Anchor: not a pin. Dealer hedging can push price away from it or speed moves "
                   "through it.")
    if c["gex_now"] > 0:
        st.markdown("**Calm zone (positive gamma).** Dealers trade against moves: dips get bought, rips get sold. "
                    "Moves tend to be slower and fade back.")
    else:
        st.markdown("**Fast zone (negative gamma).** Dealers trade with moves: drops get sold, rallies get bought. "
                    "Moves tend to run further and faster.")


# level lines are told apart by their color, so the toggles map names to colors
LINE_COLORS = {"Anchor": [GOLD], "Magnet": [PINK], "Flip": [CYAN], "Charm strikes": [GREEN, RED],
               "Opening range": ["#2563eb"], "Price": ["#6b7280"], "Call/Put walls": [WALL],
               "Yesterday H/L/C": [PREV], "Pre-market H/L": [PRE]}


def visible_colors():
    """Colors of the lines switched on in the price chart's toggles (all of them until it is drawn)."""
    shown = st.session_state.get("shown_lines", list(LINE_COLORS))
    return {col for name in shown for col in LINE_COLORS[name]}


def sr_lines(dl):
    """Chart lines for yesterday's high/low/close and the pre-market high/low (dates in the labels)."""
    out = []
    if "prev_high" in dl:
        d = f"{dl['prev_day']:%m/%d}"
        out += [(dl["prev_high"], f"{d} high {dl['prev_high']:.2f}", PREV),
                (dl["prev_low"], f"{d} low {dl['prev_low']:.2f}", PREV),
                (dl["prev_close"], f"{d} close {dl['prev_close']:.2f}", PREV)]
    if "pre_high" in dl:
        out += [(dl["pre_high"], f"Pre-mkt high {dl['pre_high']:.2f}", PRE),
                (dl["pre_low"], f"Pre-mkt low {dl['pre_low']:.2f}", PRE)]
    return out


def w_sr(c, width):
    dl = day_levels(ticker)
    S = c.get("S") or dl.get("prev_close")
    pct = lambda x: f"{(x / S - 1) * 100:+.2f}% from price" if S else None
    items = []
    if c.get("call_wall") is not None:
        items.append(("Call Wall (resistance)", f"{c['call_wall']:g}", pct(c["call_wall"])))
    if c.get("put_wall") is not None:
        items.append(("Put Wall (support)", f"{c['put_wall']:g}", pct(c["put_wall"])))
    if "prev_high" in dl:
        d = f"{dl['prev_day']:%b %d}"
        items += [(f"{d} high", f"{dl['prev_high']:,.2f}", pct(dl["prev_high"])),
                  (f"{d} low", f"{dl['prev_low']:,.2f}", pct(dl["prev_low"])),
                  (f"{d} close", f"{dl['prev_close']:,.2f}", pct(dl["prev_close"]))]
    if "pre_high" in dl:
        items += [("Pre-market high", f"{dl['pre_high']:,.2f}", pct(dl["pre_high"])),
                  ("Pre-market low", f"{dl['pre_low']:,.2f}", pct(dl["pre_low"]))]
    if not items:
        return st.caption("No support or resistance levels yet. Yahoo had no recent bars and there is no option data.")
    metric_grid(items, width, "sr")
    st.caption("Levels where price often reacts, not where it must. Walls come from option open interest (need option "
               "data); yesterday's and pre-market levels come from Yahoo 5-minute bars. Above price = resistance, "
               "below = support. Purple = walls, sky blue = yesterday, orange = pre-market on the price chart.")


def charm_chart(c, key):
    visible = visible_colors()
    d = c["by"][["strike", key]].rename(columns={key: "exposure"}).assign(zero=0.0)
    d["sign"] = d["exposure"].map(lambda v: "Positive" if v >= 0 else "Negative")
    d["label"] = d["exposure"].map(money)
    bars_ = alt.Chart(d).mark_rule(strokeWidth=5).encode(
        y=alt.Y("strike:Q", title="Strike", scale=alt.Scale(zero=False)),
        x=alt.X("zero:Q", title="$ delta change per day"),
        x2="exposure:Q",
        color=alt.Color("sign:N", scale=alt.Scale(domain=["Positive", "Negative"], range=[GREEN, RED]), legend=None),
        tooltip=[alt.Tooltip("strike:Q"), alt.Tooltip("label:N", title="Charm exposure")])
    chart = bars_
    if "#6b7280" in visible:
        chart += alt.Chart(pd.DataFrame({"y": [c["S"]]})).mark_rule(strokeDash=[4, 3], color="#6b7280").encode(y="y:Q")
    keys = c["key_lines"][c["key_lines"]["color"].isin(visible)]
    if not keys.empty:
        chart += alt.Chart(keys).mark_rule(strokeWidth=2).encode(y="y:Q", color=alt.Color("color:N", scale=None))
    st.altair_chart(chart.properties(height=380 if compact else 520), width="stretch")


def w_charm(c, width):
    if "by" not in c:
        return no_data(c)
    names = {"Calls": "call", "Puts": "put", "Total": "net"}
    if width >= 8 and not compact:
        for col, (title, key) in zip(st.columns(3), names.items()):
            with col:
                st.markdown(f"**{title}**")
                charm_chart(c, key)
    else:  # too narrow for three charts side by side: pick one
        pick = st.segmented_control("Show", list(names), default="Total", key="charm_pick",
                                    label_visibility="collapsed") or "Total"
        charm_chart(c, names[pick])
    st.caption("Green = positive, red = negative. Dashed grey = current price. Gold = Anchor. Pink = Magnet. "
               "Cyan = Flip.")


def w_price(c, width):
    # outside the 5-second fragment so a click also redraws the charm charts
    st.pills("Lines", list(LINE_COLORS), selection_mode="multi", default=list(LINE_COLORS), key="shown_lines",
             label_visibility="collapsed", help="Click to hide or show each line on the price and charm charts.")
    price_panel(c, width)


@st.fragment(run_every=5)  # redraws only this chart every 5 seconds so live trades show up
def price_panel(c, width):
    try:
        px = bars(ticker)  # Yahoo 5-minute bars, about 15 minutes delayed, cached 50 s
    except Exception:
        px = pd.DataFrame()
    if px.empty:  # e.g. symbols Yahoo doesn't carry: the chart shows live trades only
        px = pd.DataFrame({"time": pd.Series(dtype="datetime64[ns]"), "open": [], "high": [], "low": [], "close": []})
    else:  # keep New York wall time; charts convert time-zone-aware times to the PC's zone
        px = px.assign(time=px["time"].dt.tz_localize(None))
    day = px["time"].dt.date.max() if not px.empty else None
    if day is not None:
        px = px[px["time"].dt.date == day]
    style = st.segmented_control("Chart style", ["Line", "Candles"], default="Line", key="px_style",
                                 label_visibility="collapsed") or "Line"
    YAHOO, LIVE = "Yahoo 5-min (delayed)", "Finnhub live"
    lines = [px[["time", "close"]].assign(source=YAHOO)]
    candles = [px.assign(source=YAHOO)]

    # live part: Finnhub trades after the last Yahoo bar, one point per 15 seconds (or 5-minute candles)
    token = os.environ.get("FINNHUB_API_KEY")
    live_note = "Add a Finnhub key to extend this chart with live trades."
    if token:
        feed = live_feed(token)
        symbol = ticker.replace("-", ".")
        feed.watch(symbol)
        ticks = pd.DataFrame(list(feed.ticks.get(symbol, [])), columns=["ms", "close", "volume"])
        if not ticks.empty:
            ticks["time"] = pd.to_datetime(ticks["ms"], unit="ms", utc=True).dt.tz_convert(NY).dt.tz_localize(None)
            if day is not None:
                ticks = ticks[(ticks["time"].dt.date == day) & (ticks["time"] > px["time"].max())]
            live = ticks.set_index("time")["close"].resample("15s").last().dropna().reset_index()
            if not live.empty:
                if not px.empty:  # start the live line at the last Yahoo bar so the two connect
                    live = pd.concat([px[["time", "close"]].tail(1), live])
                lines.append(live.assign(source=LIVE))
            # candles: Yahoo times are bar starts, so live candles begin where the last Yahoo bar ends
            if not px.empty:
                ticks = ticks[ticks["time"] >= px["time"].max() + pd.Timedelta(minutes=5)]
            ohlc = ticks.set_index("time")["close"].resample("5min").ohlc().dropna().reset_index()
            candles.append(ohlc.assign(source=LIVE))
        live_note = f"Live from Finnhub after the last Yahoo bar (connection: {feed.status})."
    data_ = pd.concat(lines)
    if data_.empty:
        return st.caption("No price data yet today.")

    levels = list(c.get("levels", []))
    orb = px[(px["time"].dt.time >= dt.time(9, 30)) & (px["time"].dt.time < dt.time(9, 45))]
    if not orb.empty:
        levels += [(orb["high"].max(), f"OR high {orb['high'].max():.2f}", "#2563eb"),
                   (orb["low"].min(), f"OR low {orb['low'].min():.2f}", "#2563eb")]
    levels += sr_lines(day_levels(ticker))
    X = alt.X("t:T", title=None, axis=alt.Axis(format="%H:%M"))
    Y = alt.Y("close:Q", title="Price", scale=alt.Scale(zero=False))
    hover = alt.selection_point(nearest=True, on="pointerover", fields=["t"], empty=False, clear="pointerout")
    if style == "Candles":
        cd = pd.concat(candles).dropna(subset=["open", "close"])
        if cd.empty:
            return st.caption("No candles yet today.")
        # each bar covers its 5 minutes with a small gap; the wick and the hover point sit in the middle
        cd = cd.assign(t=cd["time"] + pd.Timedelta(seconds=150), x0=cd["time"] + pd.Timedelta(seconds=30),
                       x1=cd["time"] + pd.Timedelta(seconds=270),
                       dir=(cd["close"] >= cd["open"]).map({True: "up", False: "down"}))
        updown = alt.Color("dir:N", legend=None, scale=alt.Scale(domain=["up", "down"], range=[GREEN, RED]))
        tips = [alt.Tooltip("time:T", title="5-min bar", format="%H:%M"), alt.Tooltip("open:Q", format=",.2f"),
                alt.Tooltip("high:Q", format=",.2f"), alt.Tooltip("low:Q", format=",.2f"),
                alt.Tooltip("close:Q", format=",.2f"), alt.Tooltip("source:N", title="Source")]
        base = alt.Chart(cd)
        chart = (base.mark_rule(clip=True).encode(x=X, y=alt.Y("low:Q", title="Price", scale=alt.Scale(zero=False)),
                                          y2="high:Q", color=updown)
                 + base.mark_bar(clip=True).encode(x="x0:T", x2="x1:T", y="open:Q", y2="close:Q", color=updown))
        hov = cd
    else:
        hov = data_.assign(t=data_["time"])
        chart = alt.Chart(hov).mark_line(clip=True, strokeWidth=2).encode(
            x=X, y=Y, color=alt.Color("source:N", title=None, legend=alt.Legend(orient="top"),
                                      scale=alt.Scale(domain=[YAHOO, LIVE], range=["#f59e0b", "#a3e635"])))
        tips = [alt.Tooltip("time:T", title="Time", format="%H:%M:%S"),
                alt.Tooltip("close:Q", title="Price", format=",.2f"), alt.Tooltip("source:N", title="Source")]
    # crosshair: snaps to the nearest bar or point under the pointer and prints its price
    hb = alt.Chart(hov)
    # zoom: scroll wheel or pinch zooms, drag pans, double-click resets (shared by every layer's scales)
    zoom = alt.selection_interval(bind="scales")
    chart += hb.mark_point(clip=True, opacity=0, size=200).encode(x=X, y=Y, tooltip=tips).add_params(hover, zoom)
    chart += hb.mark_rule(clip=True, color="#9ca3af", strokeDash=[2, 2]).encode(x=X).transform_filter(hover)
    chart += hb.mark_circle(clip=True, size=60, color="white").encode(x=X, y=Y).transform_filter(hover)
    chart += hb.mark_text(clip=True, align="left", dx=8, dy=-10, fontWeight="bold", fontSize=13, color="white").encode(
        x=X, y=Y, text=alt.Text("close:Q", format=",.2f")).transform_filter(hover)
    visible = visible_colors()
    levels = [lv for lv in levels if lv[2] in visible]
    if levels:
        lv = pd.DataFrame(levels, columns=["y", "label", "color"])
        chart += alt.Chart(lv).mark_rule(clip=True, strokeDash=[6, 4], strokeWidth=1.8).encode(
            y="y:Q", color=alt.Color("color:N", scale=None))
        chart += alt.Chart(lv).mark_text(clip=True, align="left", dx=4, dy=-6).encode(
            y="y:Q", x=alt.value(4), text="label:N", color=alt.Color("color:N", scale=None))
    # the line colors by source while the level lines use fixed colors: keep the two color scales apart
    st.altair_chart(chart.resolve_scale(color="independent").properties(height=280 if compact else 380),
                    width="stretch")
    st.caption(f"New York time. {live_note} Blue = your 15-minute opening range. Gold = Anchor, pink = Magnet, "
               "cyan = Flip, green/red = largest + and - charm strikes, purple = Call/Put Wall, sky blue = yesterday's "
               "high/low/close, orange = pre-market high/low.")


def w_table(c, width):
    if "by" not in c:
        return no_data(c)
    by = c["by"]
    t = by.reindex(by["net"].abs().sort_values(ascending=False).index).head(15)
    st.dataframe(t.assign(**{k: t[k].map(money) for k in ["call", "put", "net", "gex"]})
                 .rename(columns={"strike": "Strike", "call": "Calls charm", "put": "Puts charm",
                                  "net": "Total charm", "gex": "Gamma (per 1%)"}),
                 hide_index=True, width="stretch")


def w_favorites(c, width):
    watch = load_watchlist()
    if not watch:
        return st.caption("No favorites yet. Search a ticker, then click ☆ Favorite.")
    show = st.segmented_control("Show", ["% change", "Price"], default="% change", key="fav_show",
                                label_visibility="collapsed") or "% change"
    try:
        q = quotes(tuple(watch))
    except Exception:
        q = {}
        st.caption("Prices unavailable right now.")
    # fixed height scrolls once the list is longer than about 8 tickers
    with st.container(height=380 if len(watch) > 8 else "content", border=False, key="fav_list"):
        for t in watch:
            # one bordered box per favorite: ticker, value and star side by side (also on phones)
            with st.container(border=True, horizontal=True, wrap=False, vertical_alignment="center",
                              horizontal_alignment="distribute", key=f"favrow_{t}"):
                st.button(t, key=f"fav_{t}", on_click=fav_view, args=(t,), width="content",
                          type="primary" if t == ticker else "secondary", help=f"View {t}")
                price, chg = q.get(t, (None, None))
                if price is None or chg is None:
                    st.markdown("–", width="content")
                else:
                    text = f"${price:,.2f}" if show == "Price" else f"{chg:+.2f}%"
                    st.markdown(f":{'green' if chg >= 0 else 'red'}[**{text}**]", width="content")
                st.button("★", key=f"unfav_{t}", on_click=fav_remove, args=(t,), type="tertiary",
                          width="content", help=f"Remove {t} from favorites")
    st.caption("Delayed about 15 min (Yahoo). Color = up or down vs. yesterday's close. Click ★ to remove.")


def w_guide(c, width):
    with st.expander("Open the guide"):
        st.markdown(GUIDE)


def live_feed(token):
    return live.get_feed(token)  # one websocket per server, shared by every open page


def w_live(c, width):
    token = os.environ.get("FINNHUB_API_KEY")
    if not token:
        return st.info("Add a free Finnhub API key to see live trades: see step 4 in README.md, then restart "
                       "the dashboard.")
    live_panel(token, width)


@st.fragment(run_every=2)  # redraws only this widget every 2 seconds
def live_panel(token, width):
    feed = live_feed(token)
    symbol = ticker.replace("-", ".")  # Finnhub writes BRK.B where Yahoo writes BRK-B
    feed.watch(symbol)
    minutes = {"5 min": 5, "15 min": 15, "60 min": 60}[
        st.segmented_control("Window", ["5 min", "15 min", "60 min"], default="15 min", key="live_win",
                             label_visibility="collapsed") or "15 min"]
    cutoff = (dt.datetime.now(dt.timezone.utc).timestamp() - minutes * 60) * 1000
    pts = [t for t in list(feed.ticks.get(symbol, [])) if t[0] >= cutoff]
    if feed.status.startswith("error"):
        st.error(f"Finnhub {feed.status}. Check FINNHUB_API_KEY, then restart the dashboard.")
    if not pts:
        return st.caption(f"Connection: {feed.status}. Waiting for {symbol} trades. Finnhub only sends trades "
                          "while the stock is trading (9:30 a.m. to 4 p.m. New York for most US stocks), and the "
                          "chart starts from when you opened it.")
    df = pd.DataFrame(pts, columns=["ms", "price", "volume"])
    df["time"] = pd.to_datetime(df["ms"], unit="ms", utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    per_sec = df.set_index("time")["price"].resample("1s").last().dropna().reset_index()  # busy tickers trade 100s/sec
    last, first = df["price"].iloc[-1], df["price"].iloc[0]
    metric_grid([("Last trade", f"${last:,.2f}", f"{df['time'].iloc[-1]:%H:%M:%S} NY"),
                 (f"Change, last {minutes} min", f"{(last / first - 1) * 100:+.2f}%", f"{last - first:+,.2f}"),
                 ("Trades", f"{len(df):,}", f"{df['volume'].sum():,.0f} shares")], width, "live")
    line = alt.Chart(per_sec).mark_line(color=GREEN if last >= first else RED, strokeWidth=2).encode(
        x=alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M:%S")),
        y=alt.Y("price:Q", title=None, scale=alt.Scale(zero=False)),
        tooltip=[alt.Tooltip("time:T", format="%H:%M:%S"), alt.Tooltip("price:Q", format=",.2f")])
    st.altair_chart(line.properties(height=220 if compact else 280), width="stretch")
    st.caption(f"Real-time trades from Finnhub, one point per second. Connection: {feed.status}.")


RENDER = {"summary": w_summary, "favorites": w_favorites, "live": w_live, "price": w_price, "levels": w_levels,
          "sr": w_sr, "charm": w_charm, "table": w_table, "guide": w_guide}


@st.fragment(run_every=dt.timedelta(minutes=every))
def board():
    if st.session_state.pop("full_rerun", False):
        st.rerun()
    c = build()
    if "info" in c:
        info = c["info"]
        if info["delayed"]:
            st.warning(f"DELAYED DATA ({info['source']}). {info['note']}")
        else:
            st.success(f"LIVE DATA ({info['source']}). {info['note']}")
        st.caption(f"Quote time: {info['as_of'] or 'unknown'} (UTC). Dashboard refreshed "
                   f"{dt.datetime.now(NY):%H:%M:%S} New York. Open interest is reported once a day, as of the "
                   "previous session's close."
                   + (f" Tradytics calls left today: {info['calls_left_today']}." if info["calls_left_today"] else ""))
    if "msg" in c:
        getattr(st, c["msg"][0])(c["msg"][1])
    shown = [it for it in layout if it["show"]]
    if not shown:
        st.info("Every widget is hidden. Click **Customize layout** in the sidebar to show some.")
    for row in pack(shown):
        widths = [SIZES[it["size"]] for it in row]
        cols = st.columns(widths + ([12 - sum(widths)] if sum(widths) < 12 else []))
        for col, it in zip(cols, row):
            with col.container(border=True):
                st.markdown(f"**{WIDGETS[it['id']]}**")
                RENDER[it["id"]](c, SIZES[it["size"]])


GUIDE = """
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

**Customizing the page.** Click **Customize layout** at the top of the sidebar: tick a widget to show it, pick its width
(Small = 1/3 of a row, Medium = 1/2, Large = 2/3, Full = whole row) and move it with the arrows. Your layout is
saved and comes back next time.

**Limits.** Black-Scholes with no dividends. Open interest is from yesterday's close. Yahoo data is delayed about
15 minutes. This is an educational tool, not financial advice.
"""

board()
