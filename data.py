"""Option-chain sources. Each chain function returns (DataFrame[type, strike, iv, oi], info dict)."""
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


def quotes(symbols):
    """{symbol: (price, % change vs previous close)} for many tickers in one Yahoo request (delayed)."""
    def get(op, crumb):
        url = ("https://query1.finance.yahoo.com/v7/finance/quote?crumb=" + crumb + "&symbols="
               + urllib.parse.quote(",".join(symbols)))
        return json.load(op.open(url, timeout=10))["quoteResponse"]["result"]
    return {q["symbol"]: (q.get("regularMarketPrice"), q.get("regularMarketChangePercent"))
            for q in _yahoo_call(get)}


def snapshots(symbols):
    """{symbol: {name, price, change, pct}} for the home screen, one Yahoo request (delayed)."""
    def get(op, crumb):
        url = ("https://query1.finance.yahoo.com/v7/finance/quote?crumb=" + crumb + "&symbols="
               + urllib.parse.quote(",".join(symbols)))
        return json.load(op.open(url, timeout=10))["quoteResponse"]["result"]
    return {q["symbol"]: {"name": q.get("shortName") or q.get("longName") or q["symbol"],
                          "price": q.get("regularMarketPrice"), "change": q.get("regularMarketChange"),
                          "pct": q.get("regularMarketChangePercent")}
            for q in _yahoo_call(get)}


def logo_url(symbol, token):
    """The company's logo image URL from Finnhub's company profile, or None (ETFs and indexes have none)."""
    url = (f"https://finnhub.io/api/v1/stock/profile2?symbol={urllib.parse.quote(symbol)}"
           f"&token={urllib.parse.quote(token)}")
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.load(r).get("logo") or None
    except Exception:
        return None


def intraday_bars(symbol, days=1):
    """The last `days` sessions of 5-minute bars from Yahoo (it keeps 60 days), regular hours, New York time."""
    def get(op, _c):
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={days}d&interval=5m"
        return json.load(op.open(url, timeout=15))["chart"]["result"][0]
    j = _yahoo_call(get)
    q = j["indicators"]["quote"][0]
    t = pd.to_datetime(j.get("timestamp", []), unit="s", utc=True).tz_convert("America/New_York")
    return pd.DataFrame({"time": t, "open": q.get("open", []), "high": q.get("high", []), "low": q.get("low", []),
                         "close": q.get("close", [])}).dropna()


def day_levels(symbol):
    """Yesterday's regular-session high, low and close and today's pre-market (4:00 to 9:30) high and low.

    "Today" is the newest day in Yahoo's data, the same day the price chart shows. Pre-market is None when that day
    had none (e.g. symbols without extended hours).
    """
    def get(op, _c):
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
               "?range=5d&interval=5m&includePrePost=true")
        return json.load(op.open(url, timeout=15))["chart"]["result"][0]
    j = _yahoo_call(get)
    q = j["indicators"]["quote"][0]
    t = pd.to_datetime(j.get("timestamp", []), unit="s", utc=True).tz_convert("America/New_York")
    df = pd.DataFrame({"time": t, "high": q.get("high", []), "low": q.get("low", []),
                       "close": q.get("close", [])}).dropna()
    if df.empty:
        raise DataError(f"Yahoo has no recent bars for {symbol}.")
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
    if not pre.empty:
        out.update(pre_high=pre["high"].max(), pre_low=pre["low"].min())
    return out


PROVIDERS = {
    "Tradytics (live, needs API key)": (tradytics_expirations, tradytics_chain),
    "Yahoo Finance (free, delayed)": (yahoo_expirations, yahoo_chain),
}
