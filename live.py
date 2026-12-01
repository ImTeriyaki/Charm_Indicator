"""Finnhub real-time trades over a websocket (docs: https://finnhub.io/docs/api/websocket-trades).

One LiveFeed per dashboard server runs in a background thread. The API key stays on the server.
"""
import json
import sys
import threading
import time
import types
from collections import deque

import websocket  # websocket-client

# Finnhub allows one connection per key and rate-limits new ones. Streamlit re-imports this file whenever the
# app's code changes, which would start a second connection, so the feeds live in a registry module that has no
# file and therefore is never reloaded.
_REG = sys.modules.setdefault("_charm_live_registry", types.ModuleType("_charm_live_registry"))
if not hasattr(_REG, "feeds"):
    _REG.feeds, _REG.lock = {}, threading.Lock()


def get_feed(token):
    """The one LiveFeed for this key in this server process."""
    with _REG.lock:
        if token not in _REG.feeds:
            _REG.feeds[token] = LiveFeed(token)
        return _REG.feeds[token]


class LiveFeed:
    def __init__(self, token):
        self.token = token
        self.ticks = {}   # symbol -> deque of (time in ms, price, volume)
        self.status = "connecting"
        self.ws = None
        self._lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True).start()

    def watch(self, symbol):
        """Start receiving trades for a symbol (kept until the server restarts; Finnhub's free plan allows 50)."""
        with self._lock:
            if symbol in self.ticks:
                return
            self.ticks[symbol] = deque(maxlen=50_000)
        try:
            self.ws.send(json.dumps({"type": "subscribe", "symbol": symbol}))
        except Exception:
            pass  # not connected yet: _open subscribes everything

    def _run(self):
        while True:
            self.ws = websocket.WebSocketApp(f"wss://ws.finnhub.io?token={self.token}", on_open=self._open,
                                             on_message=self._message, on_error=self._error)
            self.ws.run_forever(ping_interval=30, ping_timeout=10)
            # a rejected key or Finnhub's rate limit needs a long wait; a dropped connection retries fast
            time.sleep(60 if self.status.startswith(("error", "rate limited")) else 5)
            if not self.status.startswith("error"):
                self.status = "reconnecting"

    def _open(self, ws):
        self.status = "connected"
        with self._lock:
            symbols = list(self.ticks)
        for s in symbols:
            ws.send(json.dumps({"type": "subscribe", "symbol": s}))

    def _message(self, ws, raw):
        msg = json.loads(raw)
        if msg.get("type") == "trade":
            for t in msg.get("data", []):
                q = self.ticks.get(t["s"])
                if q is not None:
                    q.append((t["t"], t["p"], t.get("v", 0)))
        elif msg.get("type") == "error":
            self.status = "error: " + str(msg.get("msg", "unknown"))

    def _error(self, ws, err):
        text = str(err)
        # only a refused handshake means the key is wrong; anything else is a dropped connection that will retry
        if any(code in text for code in ("401", "403", "Unauthorized", "Forbidden")):
            self.status = f"error: Finnhub refused the key ({text[:120]})"
        elif "429" in text:
            self.status = "rate limited by Finnhub (too many new connections); retrying in a minute"
        else:
            self.status = f"reconnecting after: {text[:120]}"
