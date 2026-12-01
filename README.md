# Charm Exposure Dashboard

Charm by strike for one expiration (calls, puts and total) and the gamma Anchor, with the price chart, the Anchor, the largest charm strikes and
your 15-minute opening range. Educational tool, not financial advice.

Files:
- `app.py`: the dashboard
- `charm.py`: Black-Scholes delta and charm math (`python charm.py` runs its self-check)
- `data.py`: data sources (Tradytics, Yahoo)

## Data sources

| Source | Cost | Speed | Key |
|---|---|---|---|
| Tradytics | Free: 50 calls/day. Plus: $39/mo, 1,000/day. Pro: $69/mo | Live, refreshed about every 30 s | `TRADYTICS_API_KEY` |
| Yahoo Finance | Free | Delayed about 15 min (labeled DELAYED) | none |

Each refresh uses 1 Tradytics call, plus 1 per hour to list expirations. A full session at a 5-minute refresh is
about 80 calls, more than the Free plan's 50 a day. At a 1-minute refresh it's about 400, which needs Plus.
Open interest is updated once a day, whichever source you use. The price chart always uses Yahoo 5-minute bars.

## Run it on Windows

1. Install Python 3.10 or newer from python.org. During setup, tick **Add python.exe to PATH**.
2. Open PowerShell and go to this folder:
   ```powershell
   cd "$HOME\Desktop\DAY TRADE\charm_dashboard"
   ```
3. Install Streamlit and the search add-on, streamlit-searchbox (one time; run it again after updating from GitHub):
   ```powershell
   python -m pip install -r requirements.txt
   ```
4. Tradytics only: sign in at tradytics.com and create an API key (it starts with `tdy_`). Save it in your
   Windows user environment (one time), then **close and reopen PowerShell**:
   ```powershell
   setx TRADYTICS_API_KEY "paste-your-key-here"
   ```
   Keep the key out of files you share or upload.
5. Start the dashboard:
   ```powershell
   python -m streamlit run app.py --server.address localhost
   ```
   Your browser opens at http://localhost:8501. To stop it, press Ctrl+C in PowerShell.

## Using it

- Type a ticker or company name in the **search box** at the top ("netf" already suggests NFLX · Netflix) and click
  a suggestion to view it. Click **☆ Favorite** next to the title to save it; click **★ Favorited** to unsave it.
- Your favorites are in the **Favorites** panel at the top of the left sidebar: click one to view it, or **✕** to
  remove it. Past 8 favorites the panel scrolls. They're saved in `watchlist.json` next to `app.py` (not uploaded
  to GitHub). On Streamlit Cloud, that file resets whenever the app restarts, and everyone using the app shares it.
- In the left sidebar, pick the data source and an expiration: **Today (0DTE)**, **Next expiration**, or
  **Pick a date**.
- It refreshes on its own every 1 to 5 minutes (slider). Data is cached for 50 seconds.
- Open **How to read this dashboard** at the bottom of the page for the sign convention and what each chart means.
