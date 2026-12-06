"""Charm Exposure dashboard. Run: streamlit run app.py"""
import datetime as dt
import base64
import html
import json
import os
import re
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from streamlit_searchbox import st_searchbox

import charm
import data
import live
import sweeps

NY = ZoneInfo("America/New_York")  # the market's clock: sessions, bars, expirations
CT = ZoneInfo("America/Chicago")  # times shown on screen are Central (always one hour behind New York)
GREEN, RED, GOLD, PINK, CYAN = "#16a34a", "#dc2626", "#eab308", "#ec4899", "#06b6d4"
WALL, PREV, PRE = "#a855f7", "#0ea5e9", "#f97316"  # Call/Put Wall, yesterday's levels, pre-market levels
SWEEP = "sweeps"  # the Sweeps toggle (arrows on the candles, not a line)
HERE = os.path.dirname(os.path.abspath(__file__))

st.set_page_config(page_title="Teriyaki Stock Dashboard", layout="wide")
# Phone screens: Streamlit stacks every column, so keep favorites rows and the title row on one line,
# show numbers two per row, and shrink the biggest text.
st.html("""<style>
/* auto-refreshes every few seconds: keep the page as it is while one runs (Streamlit dims everything to a third until
   it ends, which blinks the whole page); the "Running" sign in the top corner still shows it */
[data-stale="true"] { opacity: 1 !important; transition: none !important; }
.w-title { font-weight: 600; font-size: 1rem; line-height: 1.6; display: flex; align-items: center; }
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
# Page scripts, run in the page (not in a frame): the polka-dot background (pagebg.js), React Bits effects and
# the orange edge glow on the widget boxes
for js in ("pagebg.js", "borderglow.js", "magicbento.js", "themeswitch.js", "cursor.js", "infotips.js"):
    with open(os.path.join(HERE, js), encoding="utf-8") as f:
        st.html(f"<script>{f.read()}</script>", unsafe_allow_javascript=True)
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
def _chain_slow(provider, ticker, expiry):
    return data.PROVIDERS[provider][1](ticker, expiry)


@st.cache_data(ttl=4, show_spinner=False)  # Alpaca allows 200 requests a minute: fresh every few seconds
def _chain_fast(provider, ticker, expiry):
    return data.PROVIDERS[provider][1](ticker, expiry)


def chain(provider, ticker, expiry):
    return (_chain_fast if provider.startswith("Alpaca") else _chain_slow)(provider, ticker, expiry)


@st.cache_data(ttl=50, show_spinner=False)
def bars(ticker, days=1):
    return data.intraday_bars(ticker, days)


@st.cache_data(ttl=120, show_spinner=False)
def day_levels(ticker):
    try:
        return data.day_levels(ticker)
    except Exception:
        return {}


@st.cache_data(ttl=4, show_spinner=False)  # one Alpaca request for all favorites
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
    # the open stock also goes in the address (?s=NVDA): a reload, such as the theme switch's, lands on the same page
    if t:
        st.query_params["s"] = t
    else:
        st.query_params.clear()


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
    "live": "Live price (Alpaca)",
    "price": "Price chart with levels",
    "levels": "Anchor, Magnet and Flip",
    "sweeps": "Liquidity sweeps",
    "fvg": "Fair value gaps",
    "absorb": "Absorption levels",
    "sr": "Support and resistance",
    "charm": "Charm exposure by strike",
    "table": "Largest charm strikes",
    "guide": "How to read this dashboard",
}
# What each widget, tile and chart line means, for the "i" icons (infotips.js). Plain English, and for each level:
# does price tend to come toward it, bounce off it, or slice through it. Tendencies only, not promises.
WIDGET_TIPS = {
    "summary": "The latest price and how much hedging the clock forces on calls, puts and both. Charm grows through "
               "the day and is strongest in the afternoon, especially on options expiring today.",
    "favorites": "Your saved stocks. Click one to open it, or its star to remove it.",
    "live": "Every trade as it happens, from Alpaca's free IEX feed. The chart shows the last price each second.",
    "price": "Today's price with the key levels drawn on it. Turn lines on with the buttons above the chart; hover "
             "the little i on each one to see what it means.",
    "levels": "Where dealer hedging is heaviest, and whether it pulls price in (Magnet) or lets it run (Repel). "
              "These describe how price tends to move near each strike, not which way it will go.",
    "sweeps": "Times today when price poked just past a key level, set off the stop orders resting there, and closed "
              "back inside. After a bearish sweep (above a high) price turns DOWN, away from the level, a bit more often "
              "than not; after a bullish sweep (below a low), UP. Tested on SPY, QQQ and NVDA 5-minute bars (Sep to "
              "Dec 2026): 30 minutes later price was on the sweep's side about 54% of the time, but only about 39% "
              "after a Heavy-volume sweep (heavy volume often means a real breakout). Held = no close back beyond the level in the next 6 "
              "bars; failed = there was one, so the move may be a real breakout instead. A clue, not a signal by "
              "itself. Uses the price chart's bar size (5-minute when the chart shows longer bars). Click a row to see it "
              "on the chart: a line at the swept level.",
    "fvg": "Fair value gaps: price zones that barely traded because one candle jumped past the candles on either "
           "side. Bullish (below price): price often dips back into the zone, then bounces UP. Bearish (above "
           "price): price often rallies back into it, then turns DOWN. Open = untouched, Partly filled = price "
           "has traded into part of it (Still open shows what is left), Filled = traded all the way through. "
           "Forming = the newest candle seems to make one, but it can still change until that candle closes. Tested "
           "(SPY, QQQ, NVDA, Sep to Dec 2026): price came back into about 7 in 10 gaps the same day, and the bounce "
           "from the gap was close to a coin flip, so treat it as a zone to watch, not a signal. Uses "
           "the price chart's bar size (5-minute for longer bars). Click a row to see it on the chart.",
    "absorb": "Absorption: a candle with far more volume than usual for that time of day that barely moved, so big "
              "resting orders soaked up the other side. After a drop it is buyers absorbing the selling: SUPPORT at "
              "its low, where price often bounces UP. After a rise it is sellers absorbing the buying: RESISTANCE at "
              "its high, where price often turns DOWN. Untested = price hasn't come back yet; Held = it came back "
              "and closed on the right side; Broken = a candle closed through it, so it may flip. Uses Alpaca's "
              "IEX volume (a slice of all trading; it often flags different candles than the whole market) and no buy/sell "
              "split, so it's an estimate. Tested on full-market volume (SPY, QQQ, NVDA, Sep to Dec 2026), these "
              "levels held on a retest about as often as any candle's low or high (about 50%): not a proven edge. Click a row to see it "
              "on the chart.",
    "sr": "Prices where moves often pause or turn: option walls plus yesterday's and the pre-market's highs and lows.",
    "charm": "Charm per strike: how much hedging the passing of time forces there. Green is positive, red negative, "
             "from the option owners' side. The tallest bars matter most, mostly in the afternoon.",
    "table": "The 15 strikes with the biggest charm, largest first, with their gamma.",
    "guide": "Longer explanations of every indicator, one topic per button.",
}
TIPS = {
    "price": "The latest trade price. Every level on this page is measured from it.",
    "calls": "How much the hedging on all call options changes per day just from time passing, in dollars of stock. "
             "Bigger = more buying or selling the clock forces, strongest late in the day.",
    "puts": "The same for put options: hedging that time alone forces, in dollars of stock per day.",
    "total": "Calls plus puts. The bigger this is (either sign), the more the clock pushes hedging into the close. "
             "In the afternoon price often drifts toward the strikes with the biggest charm.",
    "anchor": "The strike where dealer hedging is biggest: the most important price on the board.\n\nWhether price "
              "is pulled to it or runs through it depends on its type, in the next tile.",
    "type_magnet": "MAGNET: price is pulled TOWARD this strike.\n\nDealers sell as price rises into it and buy as it "
                   "falls into it, so moves slow down near it and price tends to stick there. It is hard to break "
                   "through; if price does break through and hold, the pull can turn into a push away.",
    "type_repel": "REPEL: price does NOT settle here.\n\nDealers sell as price drops and buy as it rises, which adds "
                  "fuel to moves. Near this strike moves speed up in whichever direction they are already going, so "
                  "price tends to slice THROUGH the line and keep going away from it, rather than stopping or "
                  "bouncing. Friendlier to breakouts.",
    "stacked_yes": "The clock effect (charm) is strongest at the same strike as the Anchor. Both point at one price: "
                   "the strongest sign that price drifts to the Anchor and pins there into the close.",
    "stacked_no": "Charm is strongest at a different strike than the Anchor, so the pull toward the Anchor late in "
                  "the day is weaker. Watch both prices.",
    "magnet": "The strike that pulls price hardest. Price tends to move TOWARD it and slow down or stall there, like a "
              "ball rolling into a dip. A natural profit target; a breakout heading away from it is more likely to "
              "stall and drift back. The pull is strongest when price is near it.",
    "flip": "Where dealer hedging switches sides. Price is not pulled to or pushed from this line; it changes HOW "
            "price moves.\n\nAbove it: calm, moves fade and chop back and forth.\nBelow it: fast, moves keep "
            "going. Dropping down through it often speeds the fall; rising up through it often calms things down.",
    "flip_none": "Hedging is on one side across the whole range shown, so there is no switch point. Check total gamma "
                 "in Price vs Flip: positive = calm, negative = fast.",
    "above_flip": "Price is ABOVE the Flip: the calm zone. Dealers lean against moves, so breakouts tend to fizzle "
                  "and price chops back and forth.",
    "below_flip": "Price is BELOW the Flip: the fast zone. Dealers add to moves, so breakouts tend to follow through "
                  "and drops can speed up.",
    "call_wall": "A ceiling. The strike above price with the most call hedging; dealers sell into rallies here, so "
                 "price tends to slow down and turn back below it. A clean break and hold above it can open a "
                 "bigger move up.",
    "put_wall": "A floor. The strike below price with the most put hedging; dealers buy dips here, so price tends to "
                "slow down and bounce above it. A clean break below it can open a bigger move down.",
    "prev_high": "Yesterday's high, one of the most-watched levels. Price coming up to it often pauses or turns back "
                 "down; breaking it and holding above is a common sign of strength.",
    "prev_low": "Yesterday's low. Price falling to it often pauses or bounces; breaking it and staying below is a "
                "common sign of weakness.",
    "prev_close": "Yesterday's closing price. Above it the stock is up on the day, below it down. Price often comes "
                  "back to test it.",
    "pre_high": "The highest price from 3:00 to 8:30 a.m. Central. An opening breakout often pauses here; getting "
                "above it and holding is a sign of strength.",
    "pre_low": "The lowest price from 3:00 to 8:30 a.m. Central. Price often pauses or bounces here; losing it is a "
               "sign of weakness.",
    "last_trade": "The price of the most recent trade on the IEX exchange, and when it happened.",
    "window_change": "How far the price moved over the window you picked above the tiles.",
    "trades": "How many trades IEX reported in the window, and how many shares changed hands. IEX is a slice of all "
              "trading, so the real totals are larger.",
}
LINE_TIPS = {
    "Anchor": "Gold. The strike with the biggest dealer hedging. If it is a Magnet type, price is pulled toward it "
              "and sticks; if it is a Repel type, price speeds through it. The Anchor type tile says which.",
    "Magnet": "Pink. Price tends to move TOWARD this line and slow down or stall there. A natural profit target.",
    "Flip": "Cyan. Not a target: above it moves are calm and fade, below it moves are fast and keep going. "
            "Dropping through it often speeds the fall.",
    "Charm strikes": "Green and red. The strikes with the biggest charm (the clock effect). In the afternoon price "
                     "often drifts toward the biggest ones, especially on today's expiration.",
    "Opening range": "Blue. High and low of the first 15 minutes (8:30 to 8:45 a.m. Central). Breaking out above "
                     "the high or below the low is the entry signal; inside the box is chop.",
    "Price": "Gray. The latest price, so you can see where it sits against every other line.",
    "Call/Put walls": "Purple. Call Wall above price acts as a ceiling (price tends to turn back down), Put Wall "
                      "below acts as a floor (price tends to bounce). A clean break through either can run further.",
    "Yesterday H/L/C": "Sky blue. Yesterday's high, low and close. Price often pauses or turns at the high and low; "
                       "breaking one and holding beyond it often keeps going.",
    "Sweeps": "Arrows on the candles where price swept a level: a red arrow above a candle that poked above a high "
              "and closed back below (often turns down), a green arrow below one that poked under a low and closed "
              "back above (often turns up). A light circle means the candle is still open: a possible sweep, "
              "confirmed if it closes back inside.",
    "Pre-market H/L": "Orange. The 3:00 to 8:30 a.m. Central range. Breakouts often pause at these; holding beyond "
                      "one is a sign of strength (above) or weakness (below).",
}
SIZES = {"Small": 4, "Medium": 6, "Large": 8, "Full": 12}  # out of 12 columns per row
DEFAULT_LAYOUT = [("summary", "Full"), ("favorites", "Small"), ("live", "Large"), ("price", "Full"),
                  ("sweeps", "Full"), ("fvg", "Full"), ("absorb", "Full"), ("levels", "Full"), ("sr", "Full"), ("charm", "Full"), ("table", "Full"), ("guide", "Full")]


def load_layout():
    items = [it for it in load_json("layout.json", []) if it.get("id") in WIDGETS and it.get("size") in SIZES]
    have = {it["id"] for it in items}
    return items + [{"id": i, "size": s, "show": i != "guide"} for i, s in DEFAULT_LAYOUT if i not in have]  # guide: off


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


# page titles in React Bits' GradientText style: an orange gradient that drifts across the letters (no glow)
TITLE_HTML = """<style>
.gradient-text { position: relative; display: inline-flex; align-items: center; justify-content: center; max-width: 100%;
  isolation: isolate;
  --gt-gradient: linear-gradient(90deg, GRADIENT); }
.gradient-text__inner { position: relative; display: inline-block; }
.gradient-text__content { display: inline-block;
  background-image: var(--gt-gradient); background-size: 200% 100%; -webkit-background-clip: text; background-clip: text;
  -webkit-text-fill-color: transparent; animation: gt-move 8s ease-in-out infinite alternate; }
@keyframes gt-move { from { background-position: 0% 50%; } to { background-position: 100% 50%; } }
.home-title { text-align: center; font-size: SIZE; font-weight: 700; line-height: 1.2; padding: 0.25rem 0; }
</style>
<div class="home-title" role="heading" aria-level="1"><span class="gradient-text"><span class="gradient-text__inner">
<span class="gradient-text__content">TEXT</span></span></span></div>"""


# orange magnifier for the closed search bar, URL-encoded for a CSS data URL
SEARCH_ICON = ("%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23f97316' "
               "stroke-width='3' stroke-linecap='round'%3E%3Ccircle cx='10.5' cy='10.5' r='6.5'/%3E"
               "%3Cpath d='M15.5 15.5 21 21'/%3E%3C/svg%3E")


# ---------- page header ----------
# menu bar (React Bits' CardNav in plain JavaScript): builds itself inside the empty div just before its script
with open(os.path.join(HERE, "cardnav.js"), encoding="utf-8") as f:
    st.html(f'<div class="card-nav-mount"></div><script>{f.read()}</script>', unsafe_allow_javascript=True)
# market timer under it: time left until the market opens or closes (React Bits' Counter digits)
with open(os.path.join(HERE, "markettimer.js"), encoding="utf-8") as f:
    st.html(f'<div class="market-timer-mount"></div><script>{f.read()}</script>', unsafe_allow_javascript=True)
LIGHT = st.context.theme.type == "light"  # Streamlit's light theme (the menu bar's sun/moon switch picks it)
if "view" not in st.session_state and st.query_params.get("s"):
    st.session_state.view = st.query_params["s"].upper()[:12]
ticker = st.session_state.get("view")  # None until a stock is picked: the page opens on the home screen


def gradient_title(where, text, size="clamp(2rem, 5vw, 3rem)"):
    # orange to cream: the page background (pagebg.js) is black in both themes
    where.html(TITLE_HTML.replace("TEXT", html.escape(text)).replace("SIZE", size).replace(
        "GRADIENT", "#ff5f00, #ffb347, #fff1dc, #ffb347, #ff5f00"))


if ticker is None:
    gradient_title(st, "Teriyaki Stock Dashboard")
# search bar: an orange-ringed circle with a magnifier that widens into a box on hover or click; cardnav.js places it
# in the menu bar's right corner (the search itself is a component in its own frame, styled through style_overrides)
SC = (dict(closed="#fff7ed", open="#ffffff", text="#c2410c", opt="#1c1917", hl="#fed7aa") if LIGHT
      else dict(closed="#19161c", open="#2a2420", text="#fdba74", opt="#f4f4f5", hl="#7c2d12"))  # search colors
st.html(f"""<style>
.st-key-search {{
  position: absolute; top: 0; right: 0; z-index: 1001; margin: 0; width: 46px; max-width: 100%; min-height: 46px; padding: 0 4px; gap: 0;
  border: 3px solid #f97316; border-radius: 50px; box-sizing: border-box; overflow: hidden; background: {SC['closed']};
  transition: width .3s, border-radius .3s;  /* the color switches at once, so it never trails the widening box */
}}
.st-key-search iframe {{ display: block; }}
.st-key-search:hover, .st-key-search:focus-within {{ width: 350px; border-radius: 10px; background: {SC['open']}; }}
.st-key-search::after {{
  content: ""; position: absolute; inset: 0; pointer-events: none; transition: opacity .2s;
  background: {SC['closed']} url("data:image/svg+xml,{SEARCH_ICON}") center / 20px no-repeat;
}}
.st-key-search:hover::after, .st-key-search:focus-within::after {{ opacity: 0; }}
</style>""")
with st.container(key="search"):
    st_searchbox(suggest, placeholder="Search a ticker or company", key="ticker_search", debounce=300,
                 clear_on_submit=True, submit_function=view,
                 style_overrides={"dropdown": {"width": 0, "height": 0},
                                  "searchbox": {"control": {"backgroundColor": "transparent", "border": "none",
                                                            "boxShadow": "none", "minHeight": "40px"},
                                                "placeholder": {"color": SC["text"], "whiteSpace": "nowrap", "overflow": "hidden",
                                                                "textOverflow": "ellipsis"},
                                                "input": {"color": SC["text"]},
                                                "option": {"color": SC["opt"], "backgroundColor": SC["open"],
                                                           "highlightColor": SC["hl"]}}})
watch = load_watchlist()
compact = st.session_state.get("compact", IS_PHONE)


@st.cache_data(ttl=4, show_spinner=False)  # one Alpaca request for all favorites
def snapshots(symbols):
    return data.snapshots(symbols)


@st.cache_data(ttl=7 * 86400, show_spinner=False)  # logos hardly change: one Finnhub call per ticker a week
def logo(symbol):
    token = os.environ.get("FINNHUB_API_KEY")
    return data.logo_url(symbol, token) if token else None


def spark(t, prev_close):
    """Today's 5-minute closes as a small SVG line (MagicBento's chart style), green if up, red if down, with a
    dotted line at yesterday's close. Empty when Alpaca has no bars."""
    try:
        b = bars(t)
    except Exception:
        return ""
    y = b["close"].tolist()
    if len(y) < 2:
        return ""
    lo, hi = min(y + ([prev_close] if prev_close else [])), max(y + ([prev_close] if prev_close else []))
    W, H, span = 300, 64, (hi - lo) or 1
    px = lambda i: i * W / (len(y) - 1)
    py = lambda v: 2 + (hi - v) / span * (H - 4)
    line = " ".join(f"{'M' if i == 0 else 'L'}{px(i):.1f},{py(v):.1f}" for i, v in enumerate(y))
    color = "#22c55e" if y[-1] >= (prev_close or y[0]) else "#ef4444"
    base = (f'<line x1="0" x2="{W}" y1="{py(prev_close):.1f}" y2="{py(prev_close):.1f}" stroke="#a1a1aa" '
            'stroke-width="1" stroke-dasharray="3 3" vector-effect="non-scaling-stroke" opacity="0.6"/>'
            if prev_close else "")
    # st.html strips inline SVG, so the chart goes in as an image (no animation: it redraws on each refresh)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none">{base}'
           f'<path d="{line} L{W},{H} L0,{H} Z" fill="{color}" fill-opacity="0.14"/>'
           f'<path d="{line}" fill="none" stroke="{color}" stroke-width="1.6" '
           'stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>')
    # the prices and times ride along for magicbento.js, which shows the price under the cursor
    times = ",".join(f"{x.hour % 12 or 12}:{x.minute:02d}" for x in b["time"].dt.tz_convert(CT))  # Central
    return (f'<div class="mb-spark" data-p="{",".join(f"{v:.2f}" for v in y)}" data-t="{times}" data-lo="{lo}" '
            f'data-hi="{hi}" data-h="{H}" data-c="{color}" style="position:relative">'
            f'<img alt="{html.escape(t)} today" style="width:100%;height:{H}px;display:block" '
            f'src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}"></div>')


@st.fragment(run_every=60)  # prices refresh once a minute (one Alpaca request for all the cards)
def home():
    """Start screen (under the title and search bar): one small card per favorite (logo, name, price, change)."""
    # a chart's hover tooltip can outlive the chart when you come back here; hide it
    st.html("<style>#vg-tooltip-element { display: none !important; }</style>")
    if not watch:
        return st.info("No favorites yet. Search for a stock above, then click ☆ Favorite on its page.")
    try:
        with st.spinner("Loading prices..."):
            snap = snapshots(tuple(watch))
    except data.DataError as e:
        snap = {}
        st.caption(f"Prices unavailable: {e}")
    per_row = 2 if compact else 3
    for start in range(0, len(watch), per_row):
        for col, t in zip(st.columns(per_row), watch[start:start + per_row]):
            q = snap.get(t, {})
            with col.container(border=True, key=f"widget_home_{t}"):  # widget_ key: solid panel (pagebg.js); magicbento.js styles these
                pic, name = st.columns([1, 3], vertical_alignment="center")
                url = logo(t)
                if url:
                    pic.image(url, width=44)
                else:  # funds and indexes have no logo: a lettered badge instead
                    pic.html(f'<div style="width:44px;height:44px;border-radius:12px;background:#f97316;color:#fff;'
                             f'display:flex;align-items:center;justify-content:center;font-weight:700;'
                             f'font-size:{14 if len(t) > 3 else 16}px">{html.escape(t[:4])}</div>')
                name.markdown(f"**{t}**  \n:gray[{q.get('name', '')}]")
                price, chg, pct = q.get("price"), q.get("change"), q.get("pct")
                if price is None:
                    st.metric("Price", "n/a")
                else:
                    st.metric("Price", f"${price:,.2f}",
                              None if pct is None else f"{chg:+,.2f} ({pct:+.2f}%)", label_visibility="collapsed")
                svg = spark(t, price - chg if price is not None and chg is not None else None)
                if svg:
                    st.html(svg)
                # inside this refreshing fragment a click reruns only the cards, so rerun the whole page to open it
                if st.button("Open dashboard", key=f"open_{t}", width="stretch"):
                    view(t)
                    st.rerun()


if ticker is None:
    home()
    st.stop()

h1, h2, h3 = st.container(key="hdr").columns([1, 5, 1], vertical_alignment="center")
h1.button("⌂" if compact else "← Home", on_click=view, args=(None,), width="stretch",
          help="Back to the home screen with all your favorites")
gradient_title(h2, ticker, "clamp(1.8rem, 4vw, 2.6rem)")
is_fav = ticker in watch
h3.button(("★" if is_fav else "☆") if compact else ("★ Favorited" if is_fav else "☆ Favorite"),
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
    # Alpaca by default (free, and the same keys as the prices); Yahoo when its keys are missing
    provider = st.selectbox("Data source", list(data.PROVIDERS),
                            index=list(data.PROVIDERS).index("Alpaca (free, needs API keys)" if data.alpaca_keys()
                                                             else "Yahoo Finance (free, delayed)"))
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
    REFRESH = {"5 s": 5, "15 s": 15, "30 s": 30, "1 min": 60, "2 min": 120, "5 min": 300}
    fast = provider.startswith("Alpaca")
    every = REFRESH[st.select_slider("Auto-refresh every", list(REFRESH), value="1 min",
                                     help="How often the page reloads its data: charm, Anchor, levels, the price "
                                          "chart and the live price.")]
    if not fast and every < 60:  # Yahoo blocks fast polling (HTTP 429); Tradytics allows 50 calls a day
        every = 60
        st.caption("Yahoo and Tradytics refresh at most once a minute; Alpaca can do every 5 seconds.")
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
    if df["oi"].fillna(0).sum() == 0:
        return {**c, "msg": ("info", f"{info['source']} shows open interest as 0 for every {ticker} {expiry} "
                                     "contract (Yahoo resets it overnight and refills it around the open). Charm, "
                                     "Anchor, Magnet and Flip need open interest: switch the data source, "
                                     "or try again after 8:30 a.m. Central.")}
    if df["iv"].isna().all():  # e.g. Alpaca's free feed overnight, for contracts with no fresh quotes
        return {**c, "msg": ("info", f"{info['source']} has no implied volatility yet for the {ticker} {expiry} "
                                     "contracts. Charm needs it: try **Next expiration**, or again after 8:30 a.m. "
                                     "Central.")}
    df = df.dropna()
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


BENTO_CSS = """<style>
.bento { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); grid-auto-flow: row dense; gap: 10px; }
.bento-tile { display: flex; flex-direction: column; gap: 4px; min-height: 84px; padding: 12px 14px; box-sizing: border-box;
  border-radius: 14px; background: rgba(128, 128, 128, 0.08); box-shadow: inset 0 0 0 1px rgba(128, 128, 128, 0.22);
  cursor: default !important; }
.bento-tile--wide { grid-column: span 2; }
.bento-tile__label { font-size: 12px; opacity: 0.7; }
.bento-tile__value { font-size: 24px; font-weight: 600; letter-spacing: -0.02em; line-height: 1.15;
  font-variant-numeric: tabular-nums; }  /* same-width digits: a changing number doesn't shift */
.bento-tile__note { margin-top: auto; font-size: 12px; opacity: 0.6; font-variant-numeric: tabular-nums; }
</style>"""


def info_icon(text):
    """The little "i" icon; infotips.js shows the text when you hover or tap it."""
    return f' <span class="info-i" tabindex="0" data-tip="{html.escape(text)}">i</span>' if text else ""


def metric_grid(items, width):
    """items: (label, value, note) or (label, value, note, tip) as a bento grid of tiles (magicbento.js adds the
    spotlight, edge glow and tilt). A tip puts an "i" icon on the label (infotips.js shows the text on hover).
    The first tile spans two columns when the widget is wide enough for it."""
    esc = lambda x: html.escape(str(x))
    tiles = []
    for i, (label, value, note, *tip) in enumerate(items):
        wide = " bento-tile--wide" if i == 0 and width >= 6 and len(items) >= 3 else ""
        # data-key: names the tile (magicbento.js)
        tiles.append(f'<div class="bento-tile{wide}" data-key="{esc(label)}"><div class="bento-tile__label">{esc(label)}{info_icon(tip[0] if tip else None)}</div>'
                     f'<div class="bento-tile__value">{esc(value)}</div>'
                     + (f'<div class="bento-tile__note">{esc(note)}</div>' if note else "") + "</div>")
    st.html(BENTO_CSS + '<div class="bento">' + "".join(tiles) + "</div>")


CHIP_COLORS = {"info": "#3b82f6", "warning": "#f59e0b", "error": "#ef4444", "success": "#22c55e", "muted": "#9ca3af"}
CHIP_CSS = """<style>
.status-strip { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 2px 10px; border-radius: 999px; font-size: 12px;
  line-height: 18px; color: var(--c); border: 1px solid color-mix(in srgb, var(--c) 45%, transparent);
  background: color-mix(in srgb, var(--c) 12%, transparent); cursor: default; }
.chip::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--c); }
</style>"""


def chips(*items):
    """A slim row of small status labels instead of big alert boxes. items: (kind, text) or (kind, text, tip);
    a long text shows its first sentence, all of it on hover."""
    out = []
    for kind, text, *tip in items:
        full = text.replace("**", "")
        short = full.split(" (")[0].split(". ")[0].rstrip(".")
        hover = tip[0] if tip else full
        out.append(f'<span class="chip" style="--c: {CHIP_COLORS[kind]}" title="{html.escape(hover)}">'
                   f'{html.escape(short)}{" ⓘ" if hover != short else ""}</span>')
    st.html(CHIP_CSS + '<div class="status-strip">' + "".join(out) + "</div>")


def no_data(c):
    st.caption("No data yet.")


# ---------- widgets: each draws itself inside its own box ----------
def w_summary(c, width):
    if "by" not in c:
        return no_data(c)
    by = c["by"]
    metric_grid([(f"{ticker} price", f"${c['S']:,.2f}", None, TIPS["price"]),
                 ("Calls: charm exposure", money(by["call"].sum()), None, TIPS["calls"]),
                 ("Puts: charm exposure", money(by["put"].sum()), None, TIPS["puts"]),
                 ("Total (calls + puts)", money(by["net"].sum()), None, TIPS["total"])], width)
    st.caption(f"Expiration {expiry} · {c['hours']:,.1f} hours left")


def w_levels(c, width):
    if "by" not in c:
        return no_data(c)
    S, anchor, magnet, flip = c["S"], c["anchor"], c["magnet"], c["flip"]
    pct = lambda x: f"{(x / S - 1) * 100:+.2f}% from price"
    pulls = anchor["gex"] > 0
    items = [("Anchor (heaviest gamma)", f"{anchor['strike']:g}", pct(anchor["strike"]), TIPS["anchor"]),
             ("Anchor type", "Magnet" if pulls else "Repel",
              f"{'positive' if pulls else 'negative'} gamma, {money(anchor['gex'])} per 1% move",
              TIPS["type_magnet" if pulls else "type_repel"]),
             ("Charm stacked at Anchor", "Yes" if c["stacked"] else "No", f"strongest charm at {c['charm_peak']:g}",
              TIPS["stacked_yes" if c["stacked"] else "stacked_no"])]
    if magnet is None:
        items.append(("Magnet (most + gamma)", "None", "no positive-gamma strike in range", TIPS["magnet"]))
    else:
        items.append(("Magnet (most + gamma)", f"{magnet['strike']:g}",
                      "same as Anchor" if magnet["strike"] == anchor["strike"]
                      else f"{pct(magnet['strike'])}, {money(magnet['gex'])}", TIPS["magnet"]))
    items += [("Flip (gamma changes sign)", "None in range" if flip is None else f"{flip:,.2f}",
               None if flip is None else pct(flip), TIPS["flip_none" if flip is None else "flip"]),
              ("Price vs Flip", "-" if flip is None else ("Above" if S > flip else "Below"),
               f"total gamma now {money(c['gex_now'])}",
               None if flip is None else TIPS["above_flip" if S > flip else "below_flip"])]
    metric_grid(items, width)
    if anchor["gex"] > 0 and c["stacked"]:
        chips(("success", "Strong pin at the Anchor"))
    elif anchor["gex"] > 0:
        chips(("info", "Anchor pulls price, but weaker", "Charm is strongest at another strike."))
    else:
        chips(("warning", "Anchor pushes price away", "Negative gamma: hedging speeds moves instead of pinning."))


# level lines are told apart by their color, so the toggles map names to colors
LINE_COLORS = {"Anchor": [GOLD], "Magnet": [PINK], "Flip": [CYAN], "Charm strikes": [GREEN, RED],
               "Opening range": ["#2563eb"], "Price": ["#6b7280"], "Call/Put walls": [WALL],
               "Yesterday H/L/C": [PREV], "Pre-market H/L": [PRE], "Sweeps": [SWEEP]}


def visible_colors():
    """Colors of the lines switched on in the price chart's toggles (none until you click one)."""
    shown = st.session_state.get("shown_lines", [])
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
    S = c.get("S")
    if S is None:  # no option data (weekends, nights): the last trade, not yesterday's close
        try:
            S = bars(ticker, 1)["close"].iloc[-1]
        except (data.DataError, IndexError):
            S = None
    pct = lambda x: f"{(x / S - 1) * 100:+.2f}% from price" if S else None
    items = []
    if c.get("call_wall") is not None:
        items.append(("Call Wall (resistance)", f"{c['call_wall']:g}", pct(c["call_wall"]), TIPS["call_wall"]))
    if c.get("put_wall") is not None:
        items.append(("Put Wall (support)", f"{c['put_wall']:g}", pct(c["put_wall"]), TIPS["put_wall"]))
    if "prev_high" in dl:
        d = f"{dl['prev_day']:%b %d}"
        items += [(f"{d} high", f"{dl['prev_high']:,.2f}", pct(dl["prev_high"]), TIPS["prev_high"]),
                  (f"{d} low", f"{dl['prev_low']:,.2f}", pct(dl["prev_low"]), TIPS["prev_low"]),
                  (f"{d} close", f"{dl['prev_close']:,.2f}", pct(dl["prev_close"]), TIPS["prev_close"])]
    if "pre_high" in dl:
        items += [("Pre-market high", f"{dl['pre_high']:,.2f}", pct(dl["pre_high"]), TIPS["pre_high"]),
                  ("Pre-market low", f"{dl['pre_low']:,.2f}", pct(dl["pre_low"]), TIPS["pre_low"])]
    if not items:
        return st.caption("No support or resistance levels yet. Alpaca had no recent bars and there is no option data.")
    metric_grid(items, width)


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
    # no grid lines, like the price charts (Lightweight Charts can't plot by strike, so this one stays Altair)
    st.altair_chart(chart.properties(height=380 if compact else 520).configure_axis(grid=False), width="stretch")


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


def w_price(c, width):
    # outside the refreshing fragment so a click also redraws the charm charts
    st.pills("Lines", list(LINE_COLORS), selection_mode="multi", default=[], key="shown_lines",
             label_visibility="collapsed", help="Click to hide or show each line on the price and charm charts.")
    price_panel(c, width)


_lwchart = components.declare_component("lwchart", path=os.path.join(HERE, "lwchart"))


def lw_chart(df, key, name, kind="area", lines=(), height=380, seconds=False, fit_key="", history=False,
             view_from=None, intraday=True, markers=(), box=None):
    """TradingView Lightweight Charts (lwchart/index.html): a blue area or candles, no grid, price legend on hover.
    df has time (New York wall time) and close, plus open/high/low for candles; lines are (price, label, color).
    New bars stream into the chart in place. With history, scrolling near the left edge asks for older bars:
    returns True when the chart wants them. view_from (New York wall time) is where a new chart's view starts
    (otherwise it shows everything); intraday=False hides times of day on the axis (daily and weekly bars).
    markers: Lightweight Charts series markers (arrows on bars), each with a New York wall time.
    box: a shaded zone (start, end, top, bottom, color, id) the chart jumps to when its id is new."""
    # the chart reads times as UTC, so wall time passed as if it were UTC shows unchanged; intraday times are shown
    # in Central (daily and weekly bars keep their New York date)
    def shown(t):
        t = pd.to_datetime(t)
        return (t.dt.tz_localize(NY, ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert(CT)
                .dt.tz_localize(None)) if intraday else t
    secs = (shown(df["time"]) - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)
    df = (df.assign(time=secs).dropna(subset=["time"]).astype({"time": "int64"})
          .sort_values("time").drop_duplicates("time", keep="last"))  # times must be unique
    cols = ["time", "open", "high", "low", "close"] if kind == "candles" else ["time", "close"]
    recs = df[cols].rename(columns={} if kind == "candles" else {"close": "value"}).to_dict("records")
    epoch = lambda t: int((pd.Timestamp(t) - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1))
    times = df["time"].to_numpy()
    # the bar at or before a time, so a box or marker from 5-minute bars lands on the chart's own bars
    snap = lambda t: int(times[max(0, times.searchsorted(epoch(shown(pd.Series([t])).iloc[0]), "right") - 1)])
    if box and len(times):
        box = {**box, "start": snap(box["start"]), "end": snap(box["end"])}
    asked = _lwchart(data=recs, kind=kind, name=name, height=height, dark=not LIGHT, seconds=seconds, fit_key=fit_key,
             history=history, view_from=None if view_from is None else epoch(shown(pd.Series([view_from])).iloc[0]),
             intraday=intraday,
             markers=[{**m, "time": snap(m["time"])} for m in markers] if len(times) else [], box=box,
             # the axis tag already shows each line's price, so its label drops the number ("OR high 739.27" -> "OR high")
             lines=[{"price": float(y), "title": re.sub(r"\s[-+$\d,.]+$", "", t), "color": col} for y, t, col in lines],
             key=key, default=None)
    # the chart sends the first bar it had when it reached the left edge; a stale answer (older bars already sent) is ignored
    return bool(asked) and bool(recs) and asked.get("older") == recs[0]["time"]


@st.cache_data(ttl=50, show_spinner=False)
def range_bars(ticker, timeframe, start):
    return data.range_bars(ticker, timeframe, start)


# the price chart's intervals: Alpaca bar size to fetch, and minutes to merge them into (1h and 4h are built from
# 30-minute bars starting at 9:30, as TradingView does, so they hold no pre-market minutes)
INTERVALS = {"1m": ("1Min", 1), "5m": ("5Min", 5), "15m": ("15Min", 15), "30m": ("30Min", 30), "1h": ("30Min", 60),
             "4h": ("30Min", 240), "1D": ("1Day", None), "1W": ("1Week", None)}
# ranges: default interval, how far back the range starts (1D: the newest session), intervals offered
# (only sizes that keep a range to a few thousand bars)
RANGES = {"1D": ("5m", None, ["1m", "5m", "15m", "30m", "1h"]),
          "1W": ("30m", 7, ["5m", "15m", "30m", "1h", "4h"]),
          "3M": ("1D", 92, ["15m", "30m", "1h", "4h", "1D"]),
          "YTD": ("1D", "ytd", ["1h", "4h", "1D", "1W"]),
          "1Y": ("1D", 366, ["1h", "4h", "1D", "1W"]),
          "5Y": ("1W", 5 * 366, ["1D", "1W"])}
FIRST_DAY = dt.date(2016, 1, 1)  # Alpaca's free history starts in 2016
MAX_BARS = 20_000  # stop loading older bars past this


def merge_bars(df, minutes):
    """Regular-hours bars merged into `minutes`-long bars counted from each day's 9:30 open."""
    since_open = df["time"].dt.hour * 60 + df["time"].dt.minute - 570
    start = df["time"].dt.normalize() + pd.to_timedelta(570 + since_open // minutes * minutes, unit="min")
    return (df.assign(time=start).groupby("time", as_index=False)
            .agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"),
                 **({"volume": ("volume", "sum")} if "volume" in df else {})))


def with_live(hist, tf, minutes):
    """The chart's bars plus Alpaca stream trades: ([close-only frames], [candle frames]). Up to 30-minute bars: new
    bars (or points every 15 seconds on the line) after the last one; longer bars: the trades move the newest bar
    (its close, high and low) in place."""
    lines, candles = [hist[["time", "close"]]], [hist]
    keys = data.alpaca_keys()
    if not keys or hist.empty:
        return lines, candles
    feed = live_feed(keys)
    symbol = data.alpaca_symbol(ticker)
    feed.watch(symbol)
    ticks = pd.DataFrame(list(feed.ticks.get(symbol, [])), columns=["ms", "close", "volume"])
    if not ticks.empty:
        ticks["time"] = pd.to_datetime(ticks["ms"], unit="ms", utc=True).dt.tz_convert(NY).dt.tz_localize(None)
        tod = ticks["time"].dt.time  # the bars are regular hours only, so pre-market and after-hours trades stay out
        ticks = ticks[(tod >= dt.time(9, 30)) & (tod < dt.time(16))]
    t0 = hist["time"].iloc[-1]
    length = (pd.Timedelta(minutes=minutes) if minutes else pd.Timedelta(days=7 if tf == "1Week" else 1))
    if not ticks.empty:  # newest bar: the trades inside it move its close, high and low
        inside = ticks[(ticks["time"] >= t0) & (ticks["time"] < t0 + length)]["close"]
        if not inside.empty:
            i = hist.index[-1]
            hist = hist.copy()
            hist.loc[i, ["close", "high", "low"]] = [inside.iloc[-1], max(hist.at[i, "high"], inside.max()),
                                                     min(hist.at[i, "low"], inside.min())]
            lines, candles = [hist[["time", "close"]]], [hist]
    if not ticks.empty and minutes and minutes <= 30:  # and new bars after it, from trades in today's session
        after = ticks[(ticks["time"] >= t0 + length) & (ticks["time"].dt.date == t0.date())]
        live_ = after.set_index("time")["close"].resample("15s").last().dropna().reset_index()
        if not live_.empty:  # start the live line at the last bar so the two connect
            lines.append(pd.concat([hist[["time", "close"]].tail(1), live_]))
        new = after.set_index("time")["close"].resample(f"{minutes}min").ohlc()
        new["volume"] = after.set_index("time")["volume"].resample(f"{minutes}min").sum()
        candles.append(new.dropna(subset=["close"]).reset_index())
    return lines, candles


def find_sweeps(c, cd, minutes):
    """Liquidity sweeps (sweeps.py) in today's session of the candles cd, against yesterday's high and low, the
    pre-market high and low, the opening range (from 9:45), the Call and Put Walls and swing highs and lows."""
    if not minutes or cd.empty:
        return []  # daily and weekly bars: sweeps are an intraday idea
    day = cd["time"].dt.date.max()
    dl = day_levels(ticker)
    levels = [(dl.get("prev_high"), "Yesterday's high", None), (dl.get("prev_low"), "Yesterday's low", None)]
    if dl.get("day") == day:
        levels += [(dl.get("pre_high"), "Pre-market high", None), (dl.get("pre_low"), "Pre-market low", None)]
    today = cd[cd["time"].dt.date == day]
    orb = today[(today["time"].dt.time >= dt.time(9, 30)) & (today["time"].dt.time < dt.time(9, 45))]
    if not orb.empty and minutes <= 15:
        after = pd.Timestamp.combine(day, dt.time(9, 45))
        levels += [(orb["high"].max(), "Opening range high", after), (orb["low"].min(), "Opening range low", after)]
    levels += [(c.get("call_wall"), "Call Wall", None), (c.get("put_wall"), "Put Wall", None)]
    # the previous session too, for its swing highs and lows
    days = sorted(cd["time"].dt.date.unique())[-2:]
    recent = cd[cd["time"].dt.date.isin(days)]
    now = pd.Timestamp.now(tz=NY).tz_localize(None)
    forming = recent["time"].iloc[-1] + pd.Timedelta(minutes=minutes) > now
    return sweeps.detect(recent, levels, forming=forming)


def sweep_markers(found):
    """Chart arrows: a red arrow above a bearish sweep's candle, a green one below a bullish one; a hollow-looking
    circle while the candle is still open (a possible sweep)."""
    out = []
    for s in found:
        bear, maybe = s["side"] == "bearish", s["status"] == "possible"
        out.append({"time": s["time"], "position": "aboveBar" if bear else "belowBar",
                    "color": ("#fca5a5" if bear else "#86efac") if maybe else ("#ef4444" if bear else "#22c55e"),
                    "shape": "circle" if maybe else ("arrowDown" if bear else "arrowUp"),
                    "text": ("Sweep? " if maybe else "Sweep ") + SHORT.get(s["name"], s["name"])})
    return out


SHORT = {"Yesterday's high": "PDH", "Yesterday's low": "PDL", "Pre-market high": "PM high", "Pre-market low": "PM low",
         "Opening range high": "OR high", "Opening range low": "OR low"}


@st.fragment(run_every=dt.timedelta(seconds=every))  # on the sidebar's refresh: new trades go into the chart
def price_panel(c, width):
    with st.container(horizontal=True, horizontal_alignment="distribute", key="px_controls"):
        rng = st.segmented_control("Range", list(RANGES), default="1D", key="px_range",
                                   label_visibility="collapsed") or "1D"
        default_iv, span, offered = RANGES[rng]
        iv = st.segmented_control("Interval", offered, default=default_iv, key=f"px_iv_{rng}",
                                  label_visibility="collapsed", help="Bar size") or default_iv
        style = st.segmented_control("Chart style", ["Line", "Candles"], default="Candles", key="px_style",
                                     label_visibility="collapsed") or "Candles"
    tf, minutes = INTERVALS[iv]
    steps_key = f"px_steps_{ticker}_{rng}_{iv}"
    steps = st.session_state.get(steps_key, 1)  # scrolling to the left edge loads one more range's worth
    today = dt.datetime.now(NY).date()
    if span is None:  # 1D: the newest session, plus 4 more to scroll into (5 more per step)
        view, first = None, today - dt.timedelta(days=5 * steps * 7 // 5 + 5)
    else:
        view = dt.date(today.year, 1, 1) if span == "ytd" else today - dt.timedelta(days=span)
        pad = max(30, (today - view).days) * (steps - 0.75)  # a quarter-range extra to scroll into, then more
        first = view - dt.timedelta(days=int(pad))
    try:
        with st.spinner("Loading prices..."):  # shows only while Alpaca answers (bars are cached 50 s)
            px = bars(ticker, 1)  # today's 5-minute bars, for the opening range
            hist = range_bars(ticker, tf, max(FIRST_DAY, first))  # Alpaca bars (free IEX feed: real time)
    except data.DataError as e:
        chips(("error", str(e)))
        px = hist = pd.DataFrame()
    empty = pd.DataFrame({"time": pd.Series(dtype="datetime64[ns]"), "open": [], "high": [], "low": [], "close": []})
    # keep New York wall time; charts convert time-zone-aware times to the PC's zone
    px, hist = [d.assign(time=d["time"].dt.tz_localize(None)) if not d.empty else empty for d in (px, hist)]
    if minutes and minutes > 30 and not hist.empty:
        hist = merge_bars(hist, minutes)
    day = px["time"].dt.date.max() if not px.empty else None
    # the chart opens on the range itself (1D: the newest session); the bars before it are there to scroll back into
    if view:
        view_from = pd.Timestamp(view)
    elif not hist.empty:
        view_from = hist.loc[hist["time"].dt.date == hist["time"].dt.date.max(), "time"].min()
    else:
        view_from = None
    lines = [hist[["time", "close"]]]
    candles = [hist]

    lines, candles = with_live(hist, tf, minutes)
    data_ = pd.concat(lines)
    if data_.empty:
        return st.caption("No price data yet.")

    levels = list(c.get("levels", []))
    orb = px[(px["time"].dt.time >= dt.time(9, 30)) & (px["time"].dt.time < dt.time(9, 45))]
    if not orb.empty:
        levels += [(orb["high"].max(), f"OR high {orb['high'].max():.2f}", "#2563eb"),
                   (orb["low"].min(), f"OR low {orb['low'].min():.2f}", "#2563eb")]
    levels += sr_lines(day_levels(ticker))
    visible = visible_colors()
    levels = [lv for lv in levels if lv[2] in visible]
    height = 280 if compact else 380
    cd = pd.concat(candles).dropna(subset=["open", "close"])
    markers = sweep_markers(find_sweeps(c, cd, minutes)) if SWEEP in visible else []
    box, f = None, st.session_state.get("chart_focus")
    if f and f["ticker"] == ticker and minutes and not cd.empty:  # the row picked in a table (pick_table)
        markers = markers + [{"time": f["time"], "position": "belowBar" if f["up"] else "aboveBar", "color": f["color"],
                              "shape": "arrowUp" if f["up"] else "arrowDown", "text": f["text"]}]
        box = dict(start=f["start"], end=f["end"] if f["end"] is not None else cd["time"].iloc[-1], top=f["top"],
                   bottom=f["bottom"], color=f["color"], labels=f["labels"], id=f"{f['table']} {f['id']}")
    opts = dict(lines=levels, height=height, history=True, view_from=view_from, intraday=bool(minutes),
                markers=markers, box=box)
    if style == "Candles":
        if cd.empty:
            return st.caption("No candles yet.")
        older = lw_chart(cd, "px_chart", ticker, "candles", fit_key=f"{ticker} candles {rng} {iv}", **opts)
    else:
        older = lw_chart(data_, "px_chart", ticker, "area", fit_key=f"{ticker} line {rng} {iv}", **opts)
    if older and len(hist) < MAX_BARS and hist["time"].min().date() > FIRST_DAY:
        st.session_state[steps_key] = steps + 1
        st.rerun(scope="fragment")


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
    except data.DataError as e:
        q = {}
        st.caption(f"Prices unavailable: {e}")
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


def w_guide(c, width):
    with st.expander("Open the guide"):
        topic = st.pills("Pick a topic", list(GUIDE), default="Start here", key="guide_topic") or "Start here"
        with st.container(border=True):
            st.markdown(f"#### {topic}\n{GUIDE[topic]}")


def live_feed(keys):
    return live.get_feed(keys)  # one Alpaca websocket per server, shared by every open page


def w_live(c, width):
    keys = data.alpaca_keys()
    if not keys:
        return chips(("info", "Add free Alpaca API keys to see live trades",
                      "See step 4 in README.md, then restart the dashboard."))
    live_panel(keys, width)


@st.fragment(run_every=dt.timedelta(seconds=every))  # on the sidebar's refresh, from trades already streamed in
def live_panel(keys, width):
    feed = live_feed(keys)
    symbol = data.alpaca_symbol(ticker)
    feed.watch(symbol)
    minutes = {"5 min": 5, "15 min": 15, "60 min": 60}[
        st.segmented_control("Window", ["5 min", "15 min", "60 min"], default="15 min", key="live_win",
                             label_visibility="collapsed") or "15 min"]
    cutoff = (dt.datetime.now(dt.timezone.utc).timestamp() - minutes * 60) * 1000
    pts = [t for t in list(feed.ticks.get(symbol, [])) if t[0] >= cutoff]
    if feed.status.startswith("error"):
        chips(("error", f"Alpaca {feed.status}",
               "Check APCA_API_KEY_ID and APCA_API_SECRET_KEY, then restart the dashboard. It reconnects by itself."))
    if not pts:
        return st.caption(f"Waiting for {symbol} trades ({feed.status}).")
    df = pd.DataFrame(pts, columns=["ms", "price", "volume"])
    df["time"] = pd.to_datetime(df["ms"], unit="ms", utc=True).dt.tz_convert(NY).dt.tz_localize(None)
    per_sec = df.set_index("time")["price"].resample("1s").last().dropna().reset_index()  # busy tickers trade 100s/sec
    last, first = df["price"].iloc[-1], df["price"].iloc[0]
    last_at = pd.Timestamp(df["ms"].iloc[-1], unit="ms", tz="UTC").tz_convert(CT)
    metric_grid([("Last trade", f"${last:,.2f}", f"{last_at:%H:%M:%S} CT", TIPS["last_trade"]),
                 (f"Change, last {minutes} min", f"{(last / first - 1) * 100:+.2f}%", f"{last - first:+,.2f}",
                  TIPS["window_change"]),
                 ("Trades", f"{len(df):,}", f"{df['volume'].sum():,.0f} shares", TIPS["trades"])], width)
    lw_chart(per_sec.rename(columns={"price": "close"}), "live_chart", f"{symbol} live", height=220 if compact else 280,
             seconds=True, fit_key=f"{symbol} {minutes}")


def w_sweeps(c, width):
    if not data.alpaca_keys():
        return chips(("info", "Liquidity sweeps need Alpaca bars", "Add free Alpaca API keys (README.md step 4)."))
    sweeps_panel(c)


def recent_candles():
    """(candles with live trades, interval name, minutes) on the price chart's bar size when it is intraday and 30
    minutes or less, otherwise 5-minute bars; None after showing why there are none."""
    rng = st.session_state.get("px_range") or "1D"
    iv = st.session_state.get(f"px_iv_{rng}") or RANGES.get(rng, RANGES["1D"])[0]
    if INTERVALS.get(iv, (None, None))[1] is None or INTERVALS[iv][1] > 30:
        iv = "5m"
    tf, minutes = INTERVALS[iv]
    try:
        hist = range_bars(ticker, tf, dt.datetime.now(NY).date() - dt.timedelta(days=12))
    except data.DataError as e:
        return chips(("error", str(e)))
    if hist.empty:
        return st.caption("No bars yet.")
    hist = hist.assign(time=hist["time"].dt.tz_localize(None))
    return pd.concat(with_live(hist, tf, minutes)[1]).dropna(subset=["open", "close"]), iv, minutes


def ct(t):
    return f"{pd.Timestamp(t).tz_localize(NY).tz_convert(CT):%H:%M} CT"


def w_fvg(c, width):
    if not data.alpaca_keys():
        return chips(("info", "Fair value gaps need Alpaca bars", "Add free Alpaca API keys (README.md step 4)."))
    fvg_panel()


@st.fragment(run_every=dt.timedelta(seconds=every))  # on the sidebar's refresh
def fvg_panel():
    got = recent_candles()
    if not got:
        return
    cd, iv, minutes = got
    # live: the open bar's trades already fill older gaps; a gap it seems to make shows as "Forming" until it closes
    forming = cd["time"].iloc[-1] + pd.Timedelta(minutes=minutes) > pd.Timestamp.now(tz=NY).tz_localize(None)
    gaps = sweeps.fair_value_gaps(cd)
    for g in gaps:
        if forming and g["time"] == cd["time"].iloc[-2]:  # its third bar is the open one
            g["status"] = "forming"
    if not gaps:
        return st.caption(f"No fair value gaps on {cd['time'].dt.date.max():%b %d} yet ({iv} bars).")
    chips(("muted", f"{len(gaps)} today · {sum(g['status'] != 'filled' for g in gaps)} still open · {iv} bars · "
                    "click a row to see it on the chart"))
    gaps = gaps[::-1]  # newest first
    table = pd.DataFrame([{
        "Time": ct(g["time"]), "Gap": "▲ Bullish" if g["side"] == "bullish" else "▼ Bearish",
        "Status": g["status"].capitalize(), "Zone": f"{g['bottom']:,.2f} – {g['top']:,.2f}",
        "Size": f"${g['top'] - g['bottom']:,.2f}",
        "Still open": "–" if g["open_top"] is None else f"{g['open_bottom']:,.2f} – {g['open_top']:,.2f}"}
        for g in gaps])

    def focus(i):
        g, bull = gaps[i], gaps[i]["side"] == "bullish"
        return dict(top=g["top"], bottom=g["bottom"], time=g["time"], start=g["time"] - pd.Timedelta(minutes=minutes),
                    end=g["filled_time"], color="#22c55e" if bull else "#ef4444", up=bull, text="FVG",
                    labels=[(g["top"], "FVG top"), (g["bottom"], "FVG bottom")])
    pick_table(table, [f"{g['time']} {g['side']}" for g in gaps], f"fvg_table_{ticker}_{iv}", focus)


def w_absorb(c, width):
    if not data.alpaca_keys():
        return chips(("info", "Absorption levels need Alpaca bars", "Add free Alpaca API keys (README.md step 4)."))
    absorb_panel()


@st.fragment(run_every=dt.timedelta(seconds=every))  # on the sidebar's refresh, with the live trades
def absorb_panel():
    got = recent_candles()
    if not got:
        return
    cd, iv, minutes = got
    # the open bar's volume only grows, so it can already count; its range can still widen until it closes
    forming = cd["time"].iloc[-1] + pd.Timedelta(minutes=minutes) > pd.Timestamp.now(tz=NY).tz_localize(None)
    found = sweeps.absorption(cd)
    for a in found:
        if forming and a["time"] == cd["time"].iloc[-1]:
            a["status"] = "forming"
    if not found:
        return st.caption(f"No absorption on {cd['time'].dt.date.max():%b %d} yet ({iv} bars).")
    chips(("muted", f"{len(found)} today · {sum(a['status'] != 'broken' for a in found)} not broken · {iv} bars · "
                    "click a row to see it on the chart"))
    found = found[::-1]  # newest first
    price = cd["close"].iloc[-1]
    table = pd.DataFrame([{
        "Time": ct(a["time"]), "Level": f"{a['level']:,.2f}",
        "Type": "▲ Support" if a["side"] == "support" else "▼ Resistance", "Status": a["status"].capitalize(),
        "Volume": f"{a['vol_x']:.1f}× usual", "Candle range": f"${a['range']:,.2f}",
        "From price": f"{(a['level'] - price) / price * 100:+.2f}%"} for a in found])

    def focus(i):
        a, up = found[i], found[i]["side"] == "support"
        return dict(top=a["level"], bottom=a["level"], time=a["time"], start=a["time"], end=a["broken_time"],
                    color="#22c55e" if up else "#ef4444", up=up, text="Absorption",
                    labels=[(a["level"], "Absorption " + ("support" if up else "resistance"))])
    pick_table(table, [f"{a['time']} {a['side']}" for a in found], f"absorb_table_{ticker}_{iv}", focus)


def pick_table(table, ids, key, focus):
    """A table whose picked row shows on the price chart: st.dataframe with one selectable row. The pick is kept by
    id (ids, one per row), so it stays ticked as live rows come and go; focus(row) gives the chart its box (top, bottom,
    start, end, time, color, up, text, labels). One pick at a time across tables: a newer pick elsewhere unticks this."""
    ss = st.session_state
    shown, prev, chart = ss.get(key + "_ids", []), ss.get(key + "_pick"), ss.get("chart_focus")
    rows = ss[key]["selection"]["rows"] if key in ss else []
    picked = shown[rows[0]] if rows and rows[0] < len(shown) else None
    if picked not in ids:
        picked = None  # gone (a forming row that didn't hold)
    if picked and picked == prev and (not chart or chart["table"] != key):
        picked = None  # another table's pick took the chart
    want = [ids.index(picked)] if picked else []
    if rows != want:
        ss[key] = {"selection": {"rows": want}}
    ss[key + "_ids"], ss[key + "_pick"] = ids, picked
    st.dataframe(table, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key=key)
    if picked:  # refreshed on every run, so the chart follows the live bars
        ss["chart_focus"] = dict(focus(ids.index(picked)), table=key, id=picked, ticker=ticker)
        if picked != prev:
            st.rerun()  # a new pick: the whole page, so the price chart draws it and jumps to it
    elif prev and chart and chart["table"] == key:  # unticked: take it off the chart
        del ss["chart_focus"]
        st.rerun()


@st.fragment(run_every=dt.timedelta(seconds=every))  # on the sidebar's refresh, with the live trades
def sweeps_panel(c):
    got = recent_candles()
    if not got:
        return
    cd, iv, minutes = got
    found = find_sweeps(c, cd, minutes)
    day = cd["time"].dt.date.max()
    if not found:
        return st.caption(f"No sweeps on {day:%b %d} yet ({iv} bars). They show up here as they happen.")
    last = found[-1]
    arrow = "▼ Bearish" if last["side"] == "bearish" else "▲ Bullish"
    when = ct
    kind = {"possible": "info", "watching": "info", "held": "success", "failed": "muted"}[last["status"]]
    chips((kind, f"Latest: {arrow} sweep of {last['name']} {last['level']:,.2f} at {when(last['time'])} · "
                 f"{last['status'].capitalize()}", WIDGET_TIPS["sweeps"]),
          ("muted", f"{len(found)} today · {iv} bars · click a row to see it on the chart"))
    status = {"possible": "Possible (bar open)", "watching": "Watching", "held": "Held", "failed": "Failed"}
    rows = [{"Time": when(s["time"]), "Sweep": "▼ Bearish" if s["side"] == "bearish" else "▲ Bullish",
             "Status": status[s["status"]], "Level": s["name"] + (f" (+{', '.join(s['also'])})" if s.get("also") else ""),
             "Price": f"{s['level']:,.2f}", "Wick to": f"{s['extreme']:,.2f}",
             "Past by": f"${s['poke']:,.2f} ({s['poke_pct']:.2f}%)", "Volume": "Heavy" if s["strong"] else ""}
            for s in reversed(found)]
    found = found[::-1]  # newest first, as the rows

    def focus(i):
        # one line at the swept level (a box would look like a fair value gap), over the bars that decide held or
        # failed; the candle's own wick shows how far past it went
        s, bear = found[i], found[i]["side"] == "bearish"
        name = SHORT.get(s["name"], s["name"])
        return dict(top=s["level"], bottom=s["level"], time=s["time"],
                    start=s["time"], end=s["time"] + pd.Timedelta(minutes=minutes * sweeps.HOLD),
                    color="#ef4444" if bear else "#22c55e", up=not bear, text="Sweep " + name,
                    labels=[(s["level"], "Swept " + name)])
    pick_table(pd.DataFrame(rows), [f"{s['time']} {s['side']}" for s in found], f"sweeps_table_{ticker}_{iv}", focus)


RENDER = {"summary": w_summary, "sweeps": w_sweeps, "fvg": w_fvg, "absorb": w_absorb, "favorites": w_favorites, "live": w_live, "price": w_price, "levels": w_levels,
          "sr": w_sr, "charm": w_charm, "table": w_table, "guide": w_guide}


@st.fragment(run_every=dt.timedelta(seconds=every))
def board():
    if st.session_state.pop("full_rerun", False):
        st.rerun()
    c = build()
    # data status as one slim strip of small labels (full text on hover) instead of big banners
    strip = []
    try:  # the trading day the charts and tables show (the last session while the market is closed)
        session = bars(ticker, 1)["time"].dt.date.max()
    except (data.DataError, KeyError):
        session = None
    if session and not pd.isna(session):
        today = dt.datetime.now(NY).date()
        strip.append(("info", f"Showing {session:%a, %b} {session.day}, {session.year}" + ("" if session == today else " · last session"),
                      "The trading day the price chart and the sweeps, gaps and absorption tables show. "
                      + ("That's today." if session == today else
                         f"Today is {today:%a, %b} {today.day}: the market hasn't opened yet or is closed, so this is the "
                         "most recent session.")))
    if "info" in c:
        info = c["info"]
        strip.append(("warning" if info["delayed"] else "success",
                      f"{'Delayed' if info['delayed'] else 'Live'} · {info['source']}", info["note"]))
        strip.append(("muted", f"Refreshed {dt.datetime.now(CT):%H:%M:%S} CT"))
        if info["calls_left_today"]:
            strip.append(("muted", f"Tradytics calls left: {info['calls_left_today']}"))
    if "msg" in c:
        strip.append(c["msg"])
    shown = [it for it in layout if it["show"]]
    if not shown:
        strip.append(("info", "Every widget is hidden: click Customize layout in the sidebar"))
    if strip:
        chips(*strip)
    for row in pack(shown):
        widths = [SIZES[it["size"]] for it in row]
        cols = st.columns(widths + ([12 - sum(widths)] if sum(widths) < 12 else []))
        for col, it in zip(cols, row):
            with col.container(border=True, key=f"widget_{it['id']}"):  # key: pagebg.js gives these boxes a solid panel
                # the title, with an "i" icon explaining the widget (the price chart's also carries the line tips)
                extra = f' data-lines="{html.escape(json.dumps(LINE_TIPS))}"' if it["id"] == "price" else ""
                st.html(f'<div class="w-title"{extra}>{html.escape(WIDGETS[it["id"]])}{info_icon(WIDGET_TIPS[it["id"]])}</div>')
                RENDER[it["id"]](c, SIZES[it["size"]])


# The guide, one topic per button. Plain English first, then what to do with it, then what to watch out for.
GUIDE = {
    "Start here": """
Big banks and market makers sell options to traders, then buy and sell the stock all day to protect themselves.
That hedging nudges the price. This dashboard guesses **where** those nudges happen.

Picture the price as a ball rolling on a floor. The indicators describe the floor:

| Indicator | Line | In one sentence |
|---|---|---|
| **Flip** | cyan | Above it the floor is carpet (calm); below it, ice (fast moves). |
| **Magnet** | pink | A dip in the floor: price tends to roll toward it and sit there. |
| **Anchor** | gold | The most important strike: either a dip (Magnet) or a slippery bump (Repel). |
| **Charm** | green/red | The clock effect: hedging that builds up as the day goes on. |
| **Walls** | purple | Option-based resistance above price and support below. |
| **Yesterday / pre-market** | sky blue / orange | Classic price levels many traders watch. |

**30-second routine at the open (8:30 a.m. Central):**
1. Is price **above or below the Flip**? (calm day or trending day)
2. Is there a **Magnet, Anchor or Wall just past** your opening-range breakout level? (little room to run)
3. Trading the afternoon? Watch **charm** and drift toward the Anchor.

Pick a topic above to learn each one.
""",
    "Flip": """
**In plain English:** the price where the market's mood switches.
- **Above the Flip = carpet.** Dealers buy dips and sell rips, so moves fizzle and bounce back and forth.
- **Below the Flip = ice.** Dealers sell drops and buy rallies, so moves keep sliding further and faster.

**What to do with it (opening-range breakout):**
- Breakouts **below** the Flip tend to follow through. Above it, more of them stall and snap back.
- A breakout that also **crosses** the Flip changes the floor mid-move: breaking **down through** it often speeds up;
  breaking **up through** it often slows down.

**Watch out:**
- It tells you **how** price moves, not **which way**. It's not a buy or sell signal by itself.
- "None in range" means the whole strike range is one zone. Check *total gamma now* in the Anchor panel: positive
  = carpet, negative = ice.
""",
    "Magnet": """
**In plain English:** the strike with the most positive dealer gamma: a **dip in the floor**. Price tends to roll
toward it and settle there, because dealers sell as price rises into it and buy as it falls into it.

**What to do with it:**
- A natural **target** or **slow-down zone**. If you break out and a Magnet sits just above, expect momentum to fade
  there; it's a sensible place to take profit.
- A breakout **away** from a strong Magnet is more likely to stall and drift back.

**Watch out:**
- The pull is strongest when price is **near** it. A Magnet far away matters less.
- When it's the same strike as the Anchor, only the gold Anchor line is drawn.
""",
    "Anchor": """
**In plain English:** the strike with the **biggest** dealer gamma of either sign, the most important price on the
board. The panel tells you which kind it is:
- **Magnet type (+ gamma):** a dip in the floor. Price tends to slow down and **stick** there.
- **Repel type (- gamma):** a slippery bump. Once price gets there it tends to **shoot through** fast.

**What to do with it:**
- **Charm stacked at Anchor = Yes:** the clock effect and the Anchor agree, the strongest "drift and pin there into
  the close" read.
- A repel Anchor is friendlier to breakouts; a magnet Anchor near your breakout level is an obstacle.

**Watch out:**
- It's **not a reversal sign**. A falling stock hitting a magnet Anchor usually just slows down and stalls; it
  doesn't automatically turn up.
- If price breaks through a magnet Anchor and holds, the pull can turn into a push away.
""",
    "Charm": """
**In plain English:** the **clock effect**. As the day passes, options lose time value, so dealers have to adjust
their hedges even if the price doesn't move. That pressure is weak in the morning and **strongest in the afternoon**,
especially on options expiring today.

**Reading the charm chart:** each bar is a strike. **Green** = positive, **red** = negative, shown from the point of
view of whoever **owns** the options. The tallest bars are where the afternoon hedging pressure is biggest.

**What to do with it:**
- Afternoon trades: price often **drifts toward** the big charm strikes and the Anchor into the close.
- Morning ORB trades: charm matters less; focus on the Flip, Magnet and Walls.

**Watch out:**
- Open interest doesn't say who bought and who sold, so the dashboard doesn't flip the sign to a "dealer view".
- On 0DTE the number is a per-day **rate**: with 2 hours left, the real change by the close is about 2/24 of it.
""",
    "Call & Put Walls": """
**In plain English:**
- **Call Wall (resistance):** the strike **above** price with the most call gamma. Dealer hedging tends to sell into
  rallies there.
- **Put Wall (support):** the strike **below** price with the most put gamma. Dealer hedging tends to buy dips there.

**What to do with it:**
- Between the two walls is where price usually spends the day. Breakouts toward a wall have a natural target.
- A breakout that starts **just under the Call Wall** has little room to run.
- A clean break **through** a wall can open up a bigger move.

**Watch out:** they need open interest. Overnight, Yahoo empties it for today's expiration, so walls show up after the
open (or pick **Next expiration**).
""",
    "Liquidity sweeps": """
**In plain English:** lots of traders park stop orders just past obvious levels: above yesterday's high, below the
pre-market low, past a recent swing high or low. A **sweep** is when price pokes just past the level, sets those
orders off, and then **closes back inside**. The breakout traders who jumped in are now on the wrong side.

- **Bearish sweep (red ▼):** wick above a high, close back below it. Price turns **down, away** from the level a bit more often than not.
- **Bullish sweep (green ▲):** wick below a low, close back above it. Price turns **up, away** from the level a bit more often than not.
- If the bar **closes beyond** the level instead, that's a real breakout, not a sweep.

**Reading the list:** **Held** = no bar closed back beyond the level in the next 6 bars; **Failed** = one did (often
the start of a real breakout). **Heavy** = the sweep bar traded at least 1.5x the recent average volume. Tested on SPY, QQQ and NVDA (Sep to Dec
2026): 30 minutes later price was on the sweep's side about 54% of the time overall, but only about 39% after a
**Heavy** one: heavy volume past a level often means a real breakout, so trust those sweeps less.
A light circle on the chart is a **possible** sweep on a bar that is still open.

**Watch out:** a sweep is a clue, not a signal by itself; combine it with the Flip, Magnet and Walls. The free feed
is one exchange (IEX), so a wick there can differ by a few cents from the whole market's high or low.
""",
    "Yesterday & pre-market": """
**In plain English:** classic price levels lots of traders watch, so price often reacts there.
- **Yesterday's high / low / close** (sky blue): the most-watched day-trading levels.
- **Pre-market high / low** (orange): the range traded from 3:00 to 8:30 a.m. Central.

**What to do with it:**
- Above price = possible **resistance**, below = possible **support**.
- An opening-range breakout that runs straight into yesterday's high or the pre-market high often pauses there.
- Breaking **and holding** above yesterday's high is a common sign of strength.

**Watch out:** before the 8:30 a.m. Central open the chart still shows yesterday's session, so each line is labeled with its date.
""",
    "Opening range": """
**In plain English:** the high and low of the first 15 minutes (8:30 to 8:45 a.m. Central), the blue dashed lines. Your trigger is
price **breaking out** of that box.

**How the other indicators help:**
- **Flip** says how far it might run: below the Flip (ice) runs further; above it (carpet) fizzles more.
- **Magnet, Anchor, Walls, yesterday's levels** say where it might stop: a natural target, or an obstacle if one is
  just past the breakout.

**In one line:** the opening range tells you **when** to get in; the other levels tell you **how far** it might go.
""",
    "Chart controls": """
- **Hover** anywhere on the price chart to see the price at that time (candles show open, high, low and close).
- **Line / Candles** switches the chart style. Candles are 5-minute bars, green up and red down.
- **Zoom:** scroll or pinch over the chart. **Drag** to move around. **Double-click** to reset.
- **Line buttons** above the chart hide or show each indicator line (on the charm chart too). Highlighted = shown.
- **Customize layout** (sidebar): show or hide widgets, move them and set their width. Your layout is saved.
- **Data source** (sidebar): Alpaca (default) is free with real-time stock prices, implied volatility delayed 15
  minutes and open interest from the last close; Yahoo is free and about 15 minutes delayed; Tradytics is live but
  uses your 50 calls a day.
""",
    "Limits": """
- **Open interest is yesterday's.** It's published once a day, so new same-day trades (huge on 0DTE) don't show.
- **Who's on which side is a guess.** Gamma assumes dealers are long calls and short puts. If that's wrong at a
  strike, a Magnet could act like a Repel.
- **Math:** Black-Scholes with no dividends. Yahoo data is about 15 minutes delayed.
- **These are tendencies, like a weather forecast.** News or a big order can blow through any level.
- This is an educational tool, **not financial advice**. Watch it for a few weeks before trading off it.
""",
}

board()
