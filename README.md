# Charm Exposure Dashboard

Charm by strike for one expiration (calls, puts and total) and the gamma Anchor, with the price chart, the Anchor, the largest charm strikes and
your 15-minute opening range. Educational tool, not financial advice.

Files:
- `app.py`: the dashboard
- `charm.py`: Black-Scholes delta and charm math (`python charm.py` runs its self-check)
- `data.py`: data sources (Alpaca for stock prices and, by default, option chains; Tradytics or Yahoo as other chain sources; Yahoo for ticker search)
- `live.py`: Alpaca real-time trades websocket (IEX feed) for the live price and the price chart, with reconnects
- `pagebg.js`: the page background, React Bits' Particles (ported to plain JavaScript and WebGL): a slowly turning cloud of orange particles on black (settings at the top), with a solid panel behind each widget box
- `borderglow.js`: the orange edge glow that follows the cursor on each widget box (React Bits' BorderGlow)
- `magicbento.js`: the spotlight, edge glow, tilt on hover (React Bits' MagicBento; no entrance animations) on the home cards and on the stock page's bento tiles of numbers. Status notes on the stock page are small labels under the title; hover one for the full text.
- `markettimer.js`: the market timer under the menu bar (React Bits' Counter digits; holiday list at the top)
- `themeswitch.js`: the sun/moon light-dark switch in the menu bar
- `cursor.js`: the stardust cursor, an orange twinkling star with a trail of sparkles in place of the mouse arrow (mouse and trackpad only; the charts and search box keep the normal arrow)
- `infotips.js`: the little "i" icons on widget titles, number tiles and chart-line buttons. Hover one (tap on a phone) to read what that indicator means and how price tends to act at it: pulled toward it, bouncing off it or slicing through. The texts live in `app.py` (`WIDGET_TIPS`, `TIPS`, `LINE_TIPS`)
- `lwchart/index.html`: the price and live charts (TradingView Lightweight Charts 5.3, loaded from unpkg)
- `cardnav.js`: the menu bar at the top that jumps to each widget (React Bits' CardNav; menu items at the top); it also places the search circle in its right corner

## Data sources

| Source | Cost | Speed | Key |
|---|---|---|---|
| Tradytics | Free: 50 calls/day. Plus: $39/mo, 1,000/day. Pro: $69/mo | Live, refreshed about every 30 s | `TRADYTICS_API_KEY` |
| Alpaca (default; stock prices, charts, live trades, option chains) | Free Basic plan: IEX feed, 200 requests/min, 30 streamed symbols | Stock price real time (IEX only); option IVs delayed 15 min (indicative feed); open interest from the last close | `APCA_API_KEY_ID`, `APCA_API_SECRET_KEY` |
| Yahoo Finance (option chains, ticker search) | Free | Delayed about 15 min (labeled DELAYED) | none |
| Finnhub (company logos) | Free | n/a | `FINNHUB_API_KEY` |

Each refresh uses 1 Tradytics call, plus 1 per hour to list expirations. A full session at a 5-minute refresh is
about 80 calls, more than the Free plan's 50 a day. At a 1-minute refresh it's about 400, which needs Plus.
Open interest is updated once a day, whichever source you use. Alpaca is the default **Data source** when its keys
are set (Yahoo otherwise); its open interest stays filled overnight, unlike Yahoo's for the day's expiration. Stock prices come from Alpaca: 5-minute bars for the charts and snapshots for the home cards and favorites, extended
with live trades from Alpaca's websocket. The free IEX feed shows trades on the IEX exchange only, so prices are real
time but volume is a small share of the market; with a paid plan set `ALPACA_FEED` to `sip` for every exchange.

## Run it on Windows

1. Install Python 3.10 or newer from python.org. During setup, tick **Add python.exe to PATH**.
2. Open PowerShell and go to this folder:
   ```powershell
   cd "$HOME\Desktop\DAY TRADE\charm_dashboard"
   ```
3. Install Streamlit and the add-ons (one time; run it again after updating from GitHub):
   ```powershell
   python -m pip install -r requirements.txt
   ```
4. Tradytics only: sign in at tradytics.com and create an API key (it starts with `tdy_`). Save it in your
   Windows user environment (one time), then **close and reopen PowerShell**:
   ```powershell
   setx TRADYTICS_API_KEY "paste-your-key-here"
   ```
   For **stock prices, charts and live trades** (required): sign up free at alpaca.markets, open the paper trading
   dashboard, generate an API key, and save the key ID and secret the same way:
   ```powershell
   setx APCA_API_KEY_ID "paste-your-key-id-here"
   ```
   ```powershell
   setx APCA_API_SECRET_KEY "paste-your-secret-here"
   ```
   For **company logos** (optional): sign up free at finnhub.io and save its key:
   ```powershell
   setx FINNHUB_API_KEY "paste-your-key-here"
   ```
   Keep keys out of files you share or upload; the dashboard only uses them on the server. On Streamlit Cloud, put
   them in the app's **Secrets** instead, for example `APCA_API_KEY_ID = "..."` on its own line.
5. Start the dashboard:
   ```powershell
   python -m streamlit run app.py --server.address localhost
   ```
   Your browser opens at http://localhost:8501. To stop it, press Ctrl+C in PowerShell.

## Using it

- **Times on screen are Central (CT)**: the chart axes, hover labels, the timer, "Refreshed" and the last trade. The
  market itself still runs on New York time (Central is always one hour behind), so the logic stays there.
- The **market timer** under the menu bar counts down to the next open or close of the US stock market (NYSE,
  8:30 a.m. to 3:00 p.m. Central), with weekends, holidays and noon Central early closes for 2026 and 2027. The
  dot is green when open, amber in pre-market (3:00 to 8:30 a.m. Central) and gray when closed. Add 2028's dates to the lists
  at the top of `markettimer.js` when NYSE publishes them.
- The page opens on a **home screen** titled Teriyaki Stock Dashboard (React Bits' GradientText style): one small card per favorite with its logo, name, price, today's change
  and a small chart of today's price (green if up on the day, red if down; dotted line = yesterday's close; hover it to see the price at each 5-minute mark; Alpaca). Click a card (or its **Open dashboard** button) to view that stock; **← Home** next to the title, or the
  Teriyaki Stock Dashboard logo in the menu bar, goes back. Logos come from Finnhub (needs the key); funds get a lettered badge.
- Flip the **sun/moon switch** in the menu bar for the light or dark theme (the page reloads in the new theme and
  stays on the stock you had open). A stock's page has its own address (`?s=NVDA`), so you can bookmark it.
- Hover or click the orange **search circle** in the menu bar's right corner (it opens into a search box), then type a ticker or
  company name ("netf" already suggests NFLX · Netflix) and click
  a suggestion to view it. Click **☆ Favorite** next to the title to save it; click **★ Favorited** to unsave it.
- The **Favorites** widget lists your favorites with today's % change or price (toggle at its top; Alpaca). Click one to view it, or its **★** to remove it. Past 8 favorites it scrolls.
- The **Live price (Alpaca)** widget charts real-time trades for the ticker you're viewing, one point per
  second, over the last 5, 15 or 60 minutes. It starts empty and fills from when you open it. The server keeps one
  websocket open and reconnects by itself (waiting longer after each failure, up to a minute). Alpaca allows one live
  connection per account, so running the dashboard on your PC and on Streamlit Cloud with the same keys clashes;
  the widget says so when it happens.
- The **Price chart with levels** (TradingView Lightweight Charts) opens on today's Alpaca 5-minute bars as candles (or a
  blue area under **Line**) and continues them with live trades (one point per 15 seconds), streaming new bars
  in on each refresh. Drag left to go back in time: older days load as you near the edge (up to about a year), and **Go to realtime** jumps back to the newest bar. Pick a range at its top: **1D** (5-minute bars), **1W** (30-minute), **3M**, **YTD** and **1Y** (daily) or **5Y**
  (weekly), and a bar size in the row under it: **1m, 5m, 15m, 30m, 1h, 4h, 1D, 1W** (each range offers the sizes
  that keep it to a few thousand bars; 1h and 4h bars start at the 8:30 a.m. Central open). Live trades add new bars on 30m
  and smaller and move the newest bar on bigger ones. Alpaca's free IEX history reaches back to about
  2020, so dragging 5Y further back finds little. The orange **Auto** button (top right of the chart, on by default)
  fits the price axis to the bars in view and refits it on every range change; click it off to keep the axis where
  you drag it (remembered on this browser). Switch between **Line** and **Candles** next to the ranges; hover to see the price in the top-left
  corner and the time on the bottom axis. Scroll (or pinch) to zoom and drag to move around; each level line is
  labeled on the right with its price. The **Live price** chart works the same way.
- Click **Customize layout** at the top of the sidebar to show or hide widgets, move them up or down, and set
  each one's width (Small = 1/3 of a row, Medium = 1/2, Large = 2/3, Full = whole row). Widgets fill rows left
  to right.
- Favorites and layout are saved in `watchlist.json` and `layout.json` next to `app.py` (not uploaded to GitHub).
  On Streamlit Cloud, those files reset whenever the app restarts, and everyone using the app shares them.
- **On a phone** the page switches to a compact layout by itself: numbers two per row, one charm chart at a
  time (Calls / Puts / Total picker) and shorter charts. Flip **Phone layout** in the sidebar to override it.
- In the left sidebar, pick the data source and an expiration: **Today (0DTE)**, **Next expiration**, or
  **Pick a date** (a calendar; a day with no options switches to the next expiration).
- **Line toggles** (top of the price chart): click Anchor, Magnet, Flip, Charm strikes, Opening range, Price,
  Call/Put walls, Yesterday H/L/C or Pre-market H/L to show or hide that line on the price and charm charts. They all start off.
- **Liquidity sweeps** widget (`sweeps.py`): times today when price poked just past a key level (yesterday's or the
  pre-market high/low, the opening range, the Call/Put Wall, a swing high/low) and closed back inside: bearish
  above a high, bullish below a low. Each shows the time (CT), how far it poked, Heavy when its volume was 1.5x
  the recent average (tested Sep to Dec 2026: heavy-volume sweeps turned the sweep's way less often, about 39% vs 54%), and Held or Failed over the next 6 bars. It uses the price chart's bar size (5-minute for
  longer bars) and live trades, so a sweep forming on the open bar shows as Possible. Turn on **Sweeps** above
  the price chart for arrows on the candles. Click a row to see that sweep on the chart: a line at the swept level
  over the 6 bars that decide Held or Failed.
- **Fair value gaps** widget: every fair value gap today (`sweeps.fair_value_gaps`), newest first, with its time (CT),
  direction, zone, size, the part still unfilled and Open, Partly filled or Filled. Click a row: the page scrolls to
  the price chart, which centers on that gap and shades it (from the gap's first candle until it filled, or now).
  Unselect the row to clear it. Live: each refresh updates the table and the picked gap (the open bar's trades fill
  older gaps; a gap the open bar seems to make shows as Forming until it closes), and the pick stays ticked as new
  gaps arrive.
- **Absorption levels** widget (`sweeps.absorption`): candles that traded far more volume than usual for that time of
  day (vs. the same candle on earlier days) while barely moving, so big resting orders soaked up the other side.
  After a drop: support at the candle's low; after a rise: resistance at its high. Untested, Held (came back and
  closed on the right side) or Broken (a candle closed through it); Forming while the candle is still open. Click a
  row to see the level on the price chart, like the Fair value gaps table. Alpaca's free IEX volume is a slice of all
  trading and has no buy/sell split, so these are estimates. Tested on full-market volume (Sep to Dec 2026), the
  levels held on a retest about as often as any candle's low or high: not a proven edge.
- **Support and resistance** widget: the Call Wall (most call gamma at or above price) and Put Wall (most put gamma
  at or below price) from the options, plus yesterday's high, low and close and today's pre-market high and low
  (yesterday's from Alpaca; the pre-market from Yahoo's whole-market bars, since Alpaca's free IEX feed misses most
  pre-market trades, with Alpaca as the fallback). Above price = resistance, below = support.
- It refreshes on its own (sidebar **Auto-refresh every**): once a minute by default (Alpaca can go 5 s to 5 min;
  Yahoo and Tradytics at most once a minute). The price chart and live price follow the same setting; the home
  cards' prices refresh once a minute. Implied volatility on Alpaca's free plan is still 15 minutes behind (its indicative
  feed); with a paid plan that includes OPRA, set `ALPACA_OPTIONS_FEED=opra` for real time.
- The **How to read this dashboard** guide is hidden by default; turn it on in **Customize layout**, then open it and click a topic (Start here, Flip, Magnet,
  Anchor, Charm, Walls, yesterday and pre-market levels, opening range, chart controls, limits) to read about it.
