"""Alpaca real-time trades over a websocket (docs: https://docs.alpaca.markets/docs/real-time-stock-pricing-data).

One LiveFeed per dashboard server runs in a background thread and keeps recent trades in memory; the pages read
them from there, so nothing polls Alpaca. The API keys stay on the server.
"""
import datetime as dt
import json
import os
import sys
import threading
import time
import types
from collections import deque

import websocket  # websocket-client

# The free plan's IEX feed; ALPACA_FEED=sip with a paid plan.
URL = f"wss://stream.data.alpaca.markets/v2/{os.environ.get('ALPACA_FEED', 'iex')}"
MAX_SYMBOLS = 25  # the free plan allows 30 subscribed symbols; the oldest is dropped past this

# Alpaca allows one stream connection per account on most plans. Streamlit re-imports this file whenever the app's
# code changes, which would start a second connection, so the feeds live in a registry module that has no file and
# therefore is never reloaded.
_REG = sys.modules.setdefault("_charm_live_registry", types.ModuleType("_charm_live_registry"))
if not hasattr(_REG, "alpaca"):
    _REG.alpaca, _REG.alpaca_lock = {}, threading.Lock()

# Alpaca's stream error codes (docs) -> what to tell the user, and how long to wait before reconnecting
ERRORS = {
    402: ("Alpaca refused the API keys", 300),
    404: ("Alpaca closed the stream: sign-in took too long", 5),
    405: ("too many symbols for your Alpaca plan", 60),
    406: ("Alpaca allows one live stream per account, and another one is open (the dashboard running somewhere "
          "else with the same keys?)", 60),
    407: ("the dashboard read the stream too slowly", 5),
    409: ("your Alpaca plan does not include this feed (use iex on the free plan)", 300),
}


def get_feed(keys):
    """The one LiveFeed for these (key id, secret) in this server process."""
    with _REG.alpaca_lock:
        if keys not in _REG.alpaca:
            _REG.alpaca[keys] = LiveFeed(keys)
        return _REG.alpaca[keys]


def _ms(t):
    """RFC-3339 UTC time with up to nanoseconds ("2024-01-02T15:04:05.123456789Z") -> epoch milliseconds."""
    head, _, frac = t.rstrip("Z").partition(".")
    secs = dt.datetime.fromisoformat(head).replace(tzinfo=dt.timezone.utc).timestamp()
    return int(secs * 1000) + int((frac + "000")[:3])


class LiveFeed:
    def __init__(self, keys):
        self.keys = keys
        self.ticks = {}   # symbol -> deque of (time in ms, price, size), oldest symbol first
        self.status = "connecting"
        self.ws = None
        self._ready = False  # signed in, so subscriptions can be sent
        self._wait = 2       # seconds before the next reconnect; doubles up to a minute, resets once signed in
        self._lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True).start()

    def watch(self, symbol):
        """Start receiving trades for a symbol (Alpaca writes BRK.B)."""
        drop = None
        with self._lock:
            if symbol in self.ticks:
                return
            self.ticks[symbol] = deque(maxlen=50_000)
            if len(self.ticks) > MAX_SYMBOLS:
                drop = next(iter(self.ticks))
                del self.ticks[drop]
        if drop:
            self._send({"action": "unsubscribe", "trades": [drop]})
        self._send({"action": "subscribe", "trades": [symbol]})

    def _send(self, msg):
        if self._ready:
            try:
                self.ws.send(json.dumps(msg))
            except Exception:
                pass  # dropped: the reconnect subscribes everything again

    def _run(self):
        while True:
            self._ready = False
            self.ws = websocket.WebSocketApp(URL, on_message=self._message, on_error=self._error)
            self.ws.run_forever(ping_interval=30, ping_timeout=10)
            self._ready = False
            if not self.status.startswith("error"):
                self.status = f"reconnecting in {self._wait} s"
            time.sleep(self._wait)
            self._wait = min(60, self._wait * 2)

    def _message(self, ws, raw):
        for m in json.loads(raw):
            kind = m.get("T")
            if kind == "t":
                q = self.ticks.get(m.get("S"))
                if q is not None:
                    q.append((_ms(m["t"]), m["p"], m.get("s", 0)))
            elif kind == "success" and m.get("msg") == "connected":
                ws.send(json.dumps({"action": "auth", "key": self.keys[0], "secret": self.keys[1]}))
            elif kind == "success" and m.get("msg") == "authenticated":
                self.status, self._wait, self._ready = "connected", 2, True
                with self._lock:
                    symbols = list(self.ticks)
                if symbols:
                    ws.send(json.dumps({"action": "subscribe", "trades": symbols}))
            elif kind == "error":
                text, wait = ERRORS.get(m.get("code"), (f"Alpaca error {m.get('code')}: {m.get('msg')}", 10))
                self.status, self._wait = "error: " + text, wait
                if m.get("code") in (402, 404, 406, 409):
                    ws.close()  # Alpaca ends these sessions anyway; reconnect after the wait

    def _error(self, ws, err):
        if not self.status.startswith("error"):
            self.status = f"reconnecting after: {str(err)[:120]}"
