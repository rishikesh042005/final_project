# StockRiz — upgraded project

This package preserves the HTML/CSS/JavaScript pages and Django account/watchlist backend, and adds Yahoo Finance latest-available quotes, intraday candles, historical prices, technical indicators, an experimental ML forecast API, and an NSE/BSE stock directory with UI search, filters, pagination, automatic refresh checks, and CSV import fallback.

## Run on Windows

1. Install Python 3.10+ (Python 3.11 or 3.12 recommended) and ensure `py` is on PATH.
2. Extract this ZIP.
3. Double-click `run_stockriz.bat`.
4. Wait for dependency installation and database migrations.
5. Open http://127.0.0.1:8000/ in your browser.

Django serves the existing frontend pages. Alternatively, use VS Code Live Server on port 5500; the updated `main.js` points it to the Django API at port 8000.

## API endpoints

- `GET /api/stocks/?q=bank&exchange=NSE&page=1&page_size=50` — searchable, exchange-filtered, paginated stock directory.
- `GET /api/stocks/universe/status/` — last refresh status.
- `POST /api/stocks/universe/refresh/` — manually refresh listings (throttled to one request per five minutes).
- `GET /api/stocks/quotes/?symbols=RELIANCE,TCS,INFY` — latest available Yahoo Finance quote for up to 20 listed stocks.
- `GET /api/market/indices/` — latest available Yahoo Finance quotes for Nifty 50, Sensex, Nifty Bank and Nifty IT.
- `GET /api/stocks/RELIANCE/intraday/?period=1d&interval=5m` — intraday OHLCV candles.
- `GET /api/market/indices/history/?symbol=NIFTY50&period=1d&interval=5m` — intraday index candles.
- `GET /api/stocks/RELIANCE/history/?period=1y` — historical daily close/volume data.
- `GET /api/stocks/RELIANCE/indicators/` — SMA20/SMA50, EMA12/EMA26, RSI14, MACD and signal line.
- `POST /api/predictions/` with JSON `{"symbol":"RELIANCE","horizonDays":5}` — experimental Random Forest scenario with chronological holdout MAE/RMSE. Needs at least 80 daily closes; horizon is 1–30 trading days.

## NSE/BSE stock directory

- On startup, `run_stockriz.bat` attempts to refresh the directory from exchange CSV files.
- The Markets page also checks whether the directory is older than 24 hours and attempts one automatic refresh per browser per day.
- Use **Refresh listings** on the Markets page to request a manual refresh.
- Search runs on the backend by company name, symbol, or Yahoo ticker. Use the exchange selector and page controls to browse the full directory.
- Select a stock row to load its available historical prices. A listing can exist even when Yahoo Finance has no price coverage for it.

The refresh command can also be run manually:

```bat
.venv\Scripts\activate
python backend\manage.py refresh_stock_universe
```

NSE main-board and SME CSV files are the primary source. A BSE public scrip CSV is attempted as a secondary source. Exchange websites may block automated downloads, change CSV columns, or be temporarily unavailable. In that case, the existing directory is retained and the Markets page shows the source limitation. You can still import a normalized CSV:

```csv
symbol,name,exchange,yahoo_ticker
RELIANCE,Reliance Industries,NSE,RELIANCE.NS
500325,RELIANCE INDUSTRIES LTD,BSE,500325.BO
```

```bat
python backend\manage.py import_stocks path\to\your_stocks.csv
```

## Yahoo Finance quotes and refresh behavior

- The homepage Nifty 50 card/chart and Markets page index cards use Yahoo Finance through `yfinance`; stock rows, selected-stock details, prediction reference quotes, and watchlist quotes request Yahoo data too.
- The browser refreshes visible quotes/charts every 30 seconds. The server caches quote responses for 45 seconds to reduce duplicate Yahoo requests. Quotes are fetched when the user opens the relevant page; no browser means no polling.
- The UI displays the timestamp of the latest Yahoo candle returned. If Yahoo returns no quote, the UI says unavailable rather than presenting the built-in sample prices as live.
- `yfinance` is an unofficial community-maintained interface to Yahoo Finance. This is latest-available quote polling, **not a guaranteed streaming or exchange-grade real-time feed**. Quotes may be delayed, stale outside market hours, rate-limited, or unavailable for particular symbols. Do not use this project for execution or time-critical trading.
- Supported intraday intervals include 1m, 2m, 5m, 15m, 30m and 60m/1h. Yahoo restricts intraday history windows (1-minute data is especially short; other minute bars are generally limited to about 60 days). Availability varies by ticker.
- Exchange listings and Yahoo price coverage are separate: a listed security may have no Yahoo ticker or no price history.
- The experimental forecast is an educational model, not a validated trading system. Historical holdout metrics do not predict future accuracy. Technical indicators are descriptive, not buy/sell instructions.
- The Random Forest forecast is an educational experiment, not a validated trading system. Historical holdout metrics do not predict future accuracy. It is not investment advice.
- Technical indicators are descriptive calculations, not buy/sell instructions.

## Before production deployment

Set `DJANGO_DEBUG=0`, use a strong `DJANGO_SECRET_KEY`, configure `DJANGO_ALLOWED_HOSTS`, HTTPS and secure cookies, a production database, static-file hosting, logging, and a supported market-data provider. Defaults are for local development only.


## Update notes for this package

- Browser quote, watchlist, index, analysis and selected-stock refresh timers are set to 30 seconds.
- Backend quote/index cache TTL is 25 seconds so the next 30-second browser poll can normally request a fresh upstream result.
- Yahoo Finance through yfinance is latest-available polling, not guaranteed real-time streaming. A 30-second browser refresh does not mean Yahoo publishes a new exchange quote every 30 seconds.
- The prediction page uses an experimental Random Forest model trained on historical daily closes. It cannot produce exact or guaranteed future prices.
- The project ZIP intentionally excludes `.venv`; recreate the environment and install dependencies from `requirements.txt`.
