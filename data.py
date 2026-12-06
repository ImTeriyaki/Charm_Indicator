"""Data sources. Option chains (Tradytics or Yahoo) return (DataFrame[type, strike, iv, oi], info dict); stock
prices, bars and snapshots come from Alpaca."""
import datetime as dt
import http.cookiejar
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

COLS = ["type", "strike", "iv", "oi"]


class DataError(Exception):
    pass


# ---------- Tradytics (docs: https://tradytics.com/docs) ----------
def _tdy(path, **params):
    key = os.environ.get("TRADYTICS_API_KEY")
    if not key:
        raise DataError("TRADYTICS_API_KEY is not set. Follow step 4 in README.md, then restart the dashboard.")
    params["apiKey"] = key
    url = "https://tradytics.com/api/public/v1/" + path + "?" + urllib.parse.urlencode(
        {k: v for k, v in params.items() if v is not None})
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return json.load(r), r.headers
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e)["error"]
            msg = f'{err["code"]}: {err["message"]}'
        except Exception:
            msg = e.reason
        raise DataError(f"Tradytics error {e.code} ({msg})") from None


def tradytics_expirations(symbol):
    body, _ = _tdy("options/expirations", symbol=symbol)
    return [r["expiry"] for r in body["data"]]


def tradytics_chain(symbol, expiry):
    rows, cursor = [], None
    while True:
        body, hdr = _tdy("options/chain", symbol=symbol, expiry=expiry, limit=1000, cursor=cursor)
        rows += body["data"]
        cursor = body.get("next_cursor")
        if not cursor:
            break
    if not rows:
        raise DataError(f"Tradytics returned no contracts for {symbol} {expiry}.")
    df = pd.DataFrame(rows).rename(columns={"open_interest": "oi"})
    info = {
        "source": "Tradytics",
        "delayed": False,
        # each row carries the stock price from its own quote time; use the newest
        "price": float(df.dropna(subset=["underlying_price"]).sort_values("underlying_price_at")["underlying_price"].iloc[-1]),
        "as_of": df["updated_at"].max() if "updated_at" in df else None,
        "note": "Tradytics refreshes its chain about every 30 seconds.",
        "calls_left_today": hdr.get("X-RateLimit-Remaining-Day"),
    }
    return df[COLS], info


# ---------- Yahoo (free, unofficial, delayed) ----------
_Y = {}


def _yahoo_login():
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    op.addheaders = [("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36")]
    try:
        op.open("https://fc.yahoo.com", timeout=10)  # sets Yahoo's cookie even when it answers 404
    except Exception:
        pass
    return op, op.open("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=10).read().decode()


def _yahoo_chain(op, crumb, ticker, date=None):
    url = f"https://query1.finance.yahoo.com/v7/finance/options/{ticker}?crumb={crumb}" + (f"&date={date}" if date else "")
    return json.load(op.open(url, timeout=15))["optionChain"]["result"][0]


def _yahoo():
    if not _Y:
        _Y["op"], _Y["crumb"] = _yahoo_login()
    return _Y["op"], _Y["crumb"]


def _yahoo_call(fn):
    try:
        return fn(*_yahoo())
    except Exception as e:
        _Y.clear()  # crumb may have expired; the next refresh logs in again
        raise DataError(f"Yahoo request failed: {e}") from None


def yahoo_expirations(symbol):
    r = _yahoo_call(lambda op, c: _yahoo_chain(op, c, symbol))
    return [dt.datetime.fromtimestamp(e, dt.timezone.utc).date().isoformat() for e in r["expirationDates"]]


def yahoo_chain(symbol, expiry):
    ts = int(dt.datetime.fromisoformat(expiry).replace(tzinfo=dt.timezone.utc).timestamp())
    r = _yahoo_call(lambda op, c: _yahoo_chain(op, c, symbol, ts))
    o = r["options"][0] if r["options"] else {}
    rows = [{"type": t, "strike": x["strike"], "iv": x.get("impliedVolatility"), "oi": x.get("openInterest") or 0}
            for t, side in (("call", "calls"), ("put", "puts")) for x in o.get(side, [])]
    if not rows:
        raise DataError(f"Yahoo returned no contracts for {symbol} {expiry}.")
    q = r["quote"]
    info = {
        "source": "Yahoo Finance",
        "delayed": True,
        "price": q["regularMarketPrice"],
        "as_of": dt.datetime.fromtimestamp(q["regularMarketTime"], dt.timezone.utc).isoformat()
        if q.get("regularMarketTime") else None,
        "note": "Yahoo quotes are delayed about 15 minutes.",
        "calls_left_today": None,
    }
    return pd.DataFrame(rows, columns=COLS), info


def search_symbols(query, limit=5):
    """Yahoo name/ticker search -> [(symbol, name)], US stocks, ETFs and indexes only (those have the options)."""
    def get(op, _c):
        url = ("https://query1.finance.yahoo.com/v1/finance/search?newsCount=0&quotesCount=15&q="
               + urllib.parse.quote(query))
        return json.load(op.open(url, timeout=10)).get("quotes", [])
    hits = [(q["symbol"], q.get("shortname") or q.get("longname") or "") for q in _yahoo_call(get)
            if q.get("quoteType") in ("EQUITY", "ETF", "INDEX") and "." not in q.get("symbol", ".")]
    return hits[:limit]


def logo_url(symbol, token):
    """The company's logo image URL from Finnhub's company profile, or None (ETFs and indexes have none)."""
    url = (f"https://finnhub.io/api/v1/stock/profile2?symbol={urllib.parse.quote(symbol)}"
           f"&token={urllib.parse.quote(token)}")
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.load(r).get("logo") or None
    except Exception:
        return None


# ---------- Alpaca market data (docs: https://docs.alpaca.markets/docs/market-data) ----------
# Stock prices, bars and snapshots. The free plan's IEX feed is real time; set ALPACA_FEED=sip with a paid plan.
# The keys stay on the server (environment variables, or Streamlit Cloud Secrets) and are only sent to Alpaca.
ALPACA_DATA = "https://data.alpaca.markets/v2/stocks/"
ALPACA_FEED = os.environ.get("ALPACA_FEED", "iex")
NY = "America/New_York"


def alpaca_keys():
    """(key id, secret) from APCA_API_KEY_ID and APCA_API_SECRET_KEY, or None when either is missing."""
    k, s = os.environ.get("APCA_API_KEY_ID"), os.environ.get("APCA_API_SECRET_KEY")
    return (k, s) if k and s else None


def alpaca_symbol(symbol):
    return symbol.replace("-", ".")  # Alpaca writes BRK.B where Yahoo's search writes BRK-B


def _alpaca(url, **params):
    keys = alpaca_keys()
    if not keys:
        raise DataError("Alpaca keys are not set (APCA_API_KEY_ID and APCA_API_SECRET_KEY). See README.md.")
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
                                 headers={"APCA-API-KEY-ID": keys[0], "APCA-API-SECRET-KEY": keys[1]})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise DataError({401: "Alpaca refused the API keys.",
                         403: "Your Alpaca plan does not cover this data (the free plan is the IEX feed).",
                         429: "Alpaca's rate limit was hit (200 requests a minute on the free plan); retrying soon.",
                         }.get(e.code, f"Alpaca answered HTTP {e.code}.")) from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise DataError(f"Alpaca request failed: {e}") from None


def _bars_since(symbol, start, timeframe="5Min"):
    """Every bar from `start` (a date) to now, all sessions, New York time; follows next_page_token."""
    sym, rows, token = alpaca_symbol(symbol), [], None
    while True:
        params = dict(symbols=sym, timeframe=timeframe, start=start.isoformat(), limit=10000,
                      feed=ALPACA_FEED, adjustment="split")
        if token:
            params["page_token"] = token
        j = _alpaca(ALPACA_DATA + "bars", **params)
        rows += (j.get("bars") or {}).get(sym, [])
        token = j.get("next_page_token")
        if not token:
            break
    df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v"])
    return pd.DataFrame({"time": pd.to_datetime(df["t"], utc=True).dt.tz_convert(NY), "open": df["o"],
                         "high": df["h"], "low": df["l"], "close": df["c"],
                         "volume": df["v"].fillna(0)}).dropna()


def _sessions_ago(days):
    """A start date safely before the last `days` trading sessions (weekends and holidays included)."""
    return pd.Timestamp.now(tz=NY).date() - dt.timedelta(days=days * 7 // 5 + 5)


def intraday_bars(symbol, days=1):
    """The last `days` sessions of 5-minute bars from Alpaca, regular hours (9:30 to 16:00), New York time."""
    df = _bars_since(symbol, _sessions_ago(days))
    tod = df["time"].dt.strftime("%H:%M")
    df = df[(tod >= "09:30") & (tod < "16:00")]
    keep = sorted(df["time"].dt.date.unique())[-days:]
    return df[df["time"].dt.date.isin(keep)].reset_index(drop=True)


def range_bars(symbol, timeframe, start):
    """Alpaca bars of any size ("30Min", "1Day", "1Week") from `start` (a date) to now, New York time; minute bars
    keep regular hours only. Daily and weekly bars are stamped at midnight New York."""
    df = _bars_since(symbol, start, timeframe)
    if timeframe.endswith("Min"):
        tod = df["time"].dt.strftime("%H:%M")
        df = df[(tod >= "09:30") & (tod < "16:00")]
    return df.reset_index(drop=True)


def day_levels(symbol):
    """Yesterday's regular-session high, low and close and today's pre-market (4:00 to 9:30) high and low.

    "Today" is the newest day in Alpaca's bars, the same day the price chart shows. Pre-market is None when that day
    had none (the free IEX feed sees fewer early trades).
    """
    df = _bars_since(symbol, _sessions_ago(3))
    if df.empty:
        raise DataError(f"Alpaca has no recent bars for {symbol}.")
    df["day"], tod = df["time"].dt.date, df["time"].dt.strftime("%H:%M")
    regular = df[(tod >= "09:30") & (tod < "16:00")]
    today = df["day"].max()
    past = regular[regular["day"] < today]
    out = {"day": today}
    if not past.empty:
        y = past[past["day"] == past["day"].max()]
        out.update(prev_day=y["day"].iloc[0], prev_high=y["high"].max(), prev_low=y["low"].min(),
                   prev_close=y["close"].iloc[-1])
    pre = df[(df["day"] == today) & (tod >= "04:00") & (tod < "09:30")]
    # IEX misses most pre-market trades (Dec 4 2026: its SPY pre-market low was $5 above the real one), so the
    # whole market's pre-market from Yahoo comes first
    whole = yahoo_premarket(symbol, today)
    if whole:
        out.update(pre_high=whole[0], pre_low=whole[1])
    elif not pre.empty:
        out.update(pre_high=pre["high"].max(), pre_low=pre["low"].min())
    return out


def yahoo_premarket(symbol, day):
    """(high, low) traded from 4:00 to 9:30 New York on `day` on every exchange, from Yahoo's chart; None if Yahoo
    has none or fails."""
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}"
           "?interval=5m&range=5d&includePrePost=true")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.load(r)["chart"]["result"][0]
        q = res["indicators"]["quote"][0]
        df = pd.DataFrame({"time": pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert(NY),
                           "high": q["high"], "low": q["low"]}).dropna()
    except Exception:
        return None
    tod = df["time"].dt.strftime("%H:%M")
    pre = df[(df["time"].dt.date == day) & (tod >= "04:00") & (tod < "09:30")]
    return None if pre.empty else (float(pre["high"].max()), float(pre["low"].min()))


def snapshots(symbols):
    """{symbol: {name, price, change, pct}} for the home screen: one Alpaca snapshot request, plus each name once."""
    j = _alpaca(ALPACA_DATA + "snapshots", symbols=",".join(alpaca_symbol(s) for s in symbols), feed=ALPACA_FEED)
    out = {}
    for s in symbols:
        snap = j.get(alpaca_symbol(s)) or {}
        price = (snap.get("latestTrade") or {}).get("p")
        prev = (snap.get("prevDailyBar") or {}).get("c")
        change = price - prev if price is not None and prev else None
        out[s] = {"name": asset_name(s), "price": price, "change": change,
                  "pct": change / prev * 100 if change is not None else None}
    return out


def quotes(symbols):
    """{symbol: (price, % change vs previous close)} from one Alpaca snapshot request."""
    return {s: (q["price"], q["pct"]) for s, q in snapshots(symbols).items()}


_TRADING = ["https://paper-api.alpaca.markets", "https://api.alpaca.markets"]  # paper keys work on the first only


def _trading(path, **params):
    """A Trading API request (assets, option contracts) on whichever host accepts the keys; that host is kept first."""
    err = None
    for host in list(_TRADING):
        try:
            out = _alpaca(host + path, **params)
            _TRADING.sort(key=lambda h: h != host)
            return out
        except DataError as e:
            err = e
    raise err


_NAMES = {}


def asset_name(symbol):
    """The company's name from Alpaca's assets endpoint, else the symbol."""
    if symbol not in _NAMES:
        _NAMES[symbol] = symbol
        try:
            _NAMES[symbol] = _trading(f"/v2/assets/{urllib.parse.quote(alpaca_symbol(symbol))}")["name"]
        except (DataError, KeyError):
            pass
    return _NAMES[symbol]


def _pages(fetch, key):
    """`key` from every next_page_token page, joined (a list, or a dict keyed by contract); fetch(token) gets one."""
    pages, token = [], None
    while True:
        j = fetch(token)
        pages.append(j.get(key) or {})
        token = j.get("next_page_token")
        if not token:
            break
    if all(isinstance(p, dict) for p in pages):
        return {k: v for p in pages for k, v in p.items()}
    return [x for p in pages if isinstance(p, list) for x in p]


def alpaca_expirations(symbol):
    """Upcoming option expirations from Alpaca's option contracts (calls only: puts share the dates)."""
    today = pd.Timestamp.now(tz=NY).date().isoformat()
    rows = _pages(lambda tok: _trading("/v2/options/contracts", underlying_symbols=alpaca_symbol(symbol), type="call",
                                       expiration_date_gte=today, limit=10000,
                                       **({"page_token": tok} if tok else {})), "option_contracts")
    return sorted({r["expiration_date"] for r in rows})


def alpaca_chain(symbol, expiry):
    """Open interest from Alpaca's option contracts (as of the last close) and implied volatility from its option
    chain snapshots (free indicative feed, delayed 15 minutes); the stock price is the latest IEX trade."""
    sym = alpaca_symbol(symbol)
    contracts = _pages(lambda tok: _trading("/v2/options/contracts", underlying_symbols=sym, expiration_date=expiry,
                                            limit=10000, **({"page_token": tok} if tok else {})), "option_contracts")
    if not contracts:
        raise DataError(f"Alpaca returned no contracts for {symbol} {expiry}.")
    feed = os.environ.get("ALPACA_OPTIONS_FEED", "indicative")  # opra with a paid options plan
    snaps = _pages(lambda tok: _alpaca(f"https://data.alpaca.markets/v1beta1/options/snapshots/{sym}", feed=feed,
                                       expiration_date=expiry, limit=1000, **({"page_token": tok} if tok else {})),
                   "snapshots")
    rows = [{"type": c["type"], "strike": float(c["strike_price"]),
             "iv": (snaps.get(c["symbol"]) or {}).get("impliedVolatility"),
             "oi": float(c.get("open_interest") or 0)} for c in contracts]
    snap = _alpaca(ALPACA_DATA + "snapshots", symbols=sym, feed=ALPACA_FEED).get(sym) or {}
    trade = snap.get("latestTrade") or {}
    if trade.get("p") is None:
        raise DataError(f"Alpaca has no recent trade for {symbol}.")
    oi_day = max((c.get("open_interest_date") or "" for c in contracts), default="")
    info = {
        "source": "Alpaca",
        "delayed": False,
        "price": trade["p"],
        "as_of": trade.get("t"),
        "note": "Stock price is real time (IEX). Implied volatility comes from Alpaca's free indicative feed, delayed "
                f"15 minutes. Open interest is from {oi_day or 'the last close'}.",
        "calls_left_today": None,
    }
    return pd.DataFrame(rows, columns=COLS), info


PROVIDERS = {
    "Alpaca (free, needs API keys)": (alpaca_expirations, alpaca_chain),
    "Tradytics (live, needs API key)": (tradytics_expirations, tradytics_chain),
    "Yahoo Finance (free, delayed)": (yahoo_expirations, yahoo_chain),
}
