import logging
from datetime import datetime
from django.utils import timezone

from .ssl_certs import configure_system_ca_bundle

logger = logging.getLogger(__name__)


def _import_yfinance():
    configure_system_ca_bundle()
    import yfinance as yf
    return yf


def yahoo_ticker(stock):
    value = (getattr(stock, "yahoo_ticker", "") or "").strip()
    if value:
        return value
    symbol = stock.symbol.upper()
    if symbol.endswith((".NS", ".BO")):
        return symbol
    return f"{symbol}.NS"

def download_history(stock, period="1y", interval="1d"):
    """Fetch Yahoo Finance history. Returns normalized rows; raises a useful error."""
    try:
        yf = _import_yfinance()
    except ImportError as exc:
        raise RuntimeError("yfinance is not installed. Run pip install -r requirements.txt.") from exc
    ticker = yahoo_ticker(stock)
    frame = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
    if frame is None or frame.empty:
        raise RuntimeError(f"No Yahoo Finance history returned for {ticker}. Check the ticker/exchange suffix.")
    rows = []
    for stamp, row in frame.iterrows():
        close = row.get("Close")
        if close is None:
            continue
        try:
            price = float(close)
            volume = int(row.get("Volume", 0) or 0)
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        dt = stamp.to_pydatetime()
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone=timezone.get_current_timezone())
        rows.append({"timestamp": dt, "price": price, "volume": volume})
    if not rows:
        raise RuntimeError(f"No usable price rows returned for {ticker}.")
    return rows

def refresh_stock(stock, period="1y"):
    from .models import StockPrice
    rows = download_history(stock, period=period)
    StockPrice.objects.bulk_create(
        [StockPrice(stock=stock, timestamp=r["timestamp"], price=r["price"], volume=r["volume"]) for r in rows],
        ignore_conflicts=True,
    )
    latest = max(rows, key=lambda r: r["timestamp"])
    return latest

def technical_indicators(values):
    """Pure-Python SMA, EMA, RSI and MACD calculations."""
    closes = [float(v) for v in values]
    def sma(n):
        return round(sum(closes[-n:]) / n, 4) if len(closes) >= n else None
    def ema_series(n):
        if len(closes) < n:
            return []
        alpha = 2 / (n + 1)
        result = [sum(closes[:n]) / n]
        for value in closes[n:]:
            result.append(alpha * value + (1-alpha) * result[-1])
        return result
    rsi = None
    if len(closes) >= 15:
        changes = [closes[i] - closes[i-1] for i in range(1, len(closes))]
        gains = [max(x, 0) for x in changes[-14:]]
        losses = [max(-x, 0) for x in changes[-14:]]
        avg_gain, avg_loss = sum(gains)/14, sum(losses)/14
        rsi = 100.0 if avg_loss == 0 else round(100 - 100/(1 + avg_gain/avg_loss), 2)
    ema12, ema26 = ema_series(12), ema_series(26)
    macd = round(ema12[-1] - ema26[-1], 4) if ema12 and ema26 else None
    signal_line = None
    if len(closes) >= 35:
        # Compute MACD line across aligned EMA series, then its 9-period EMA.
        fast, slow = ema_series(12), ema_series(26)
        offset = len(fast) - len(slow)
        line = [fast[i+offset] - slow[i] for i in range(len(slow))]
        if len(line) >= 9:
            alpha = 2/10
            sig = sum(line[:9])/9
            for item in line[9:]:
                sig = alpha*item + (1-alpha)*sig
            signal_line = round(sig, 4)
    return {"sma20": sma(20), "sma50": sma(50), "ema12": round(ema12[-1],4) if ema12 else None,
            "ema26": round(ema26[-1],4) if ema26 else None, "rsi14": rsi,
            "macd": macd, "macdSignal": signal_line}

def experimental_forecast(values, horizon):
    """Chronological holdout evaluation plus a small RF forecast; educational only."""
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor
    prices = np.asarray([float(x) for x in values], dtype=float)
    if len(prices) < 80:
        raise RuntimeError("At least 80 daily observations are required for the experimental model.")
    def features(series, i):
        window = series[max(0, i-20):i]
        return [series[i-1], np.mean(window), np.std(window), np.mean(series[max(0,i-5):i]),
                np.mean(series[max(0,i-10):i]), (series[i-1]/series[max(0,i-5)]-1) if i>=5 else 0]
    X, y = [], []
    for i in range(20, len(prices)):
        X.append(features(prices, i)); y.append(prices[i])
    X, y = np.asarray(X), np.asarray(y)
    split = max(1, int(len(X)*0.8))
    model = RandomForestRegressor(n_estimators=160, max_depth=5, min_samples_leaf=3,
                                  random_state=42, n_jobs=-1)
    model.fit(X[:split], y[:split])
    test_pred = model.predict(X[split:]) if split < len(X) else np.array([])
    mae = float(np.mean(np.abs(test_pred-y[split:]))) if len(test_pred) else None
    rmse = float(np.sqrt(np.mean((test_pred-y[split:])**2))) if len(test_pred) else None
    # Refit on all available observations, then recursively extend with a rolling synthetic series.
    model.fit(X, y)
    series = list(prices)
    for _ in range(horizon):
        i = len(series)
        x = np.asarray([features(np.asarray(series), i)])
        series.append(float(model.predict(x)[0]))
    forecast = series[-1]
    change = (forecast/prices[-1]-1)*100
    return {"referencePrice": round(float(prices[-1]), 2), "predictedPrice": round(forecast, 2),
            "changePercent": round(float(change), 3), "mae": round(mae, 4) if mae is not None else None,
            "rmse": round(rmse, 4) if rmse is not None else None,
            "evaluation": "Chronological 80/20 holdout; metrics are historical in-sample-period test errors."}


def _clean_quote_number(value):
    try:
        number = float(value)
        return number if number == number and number not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def download_quote(stock):
    """Fetch the newest Yahoo Finance intraday bar and previous close for one stock."""
    try:
        yf = _import_yfinance()
    except ImportError as exc:
        raise RuntimeError("yfinance is not installed. Install backend/requirements.txt.") from exc
    ticker_symbol = yahoo_ticker(stock)
    ticker = yf.Ticker(ticker_symbol)
    frame = ticker.history(period="1d", interval="1m", auto_adjust=False, prepost=False)
    if frame is None or frame.empty:
        # Outside market hours Yahoo may return no minute bars; use today's daily
        # quote as the latest available, without pretending it is streaming data.
        frame = ticker.history(period="5d", interval="1d", auto_adjust=False)
    if frame is None or frame.empty:
        raise RuntimeError(f"Yahoo Finance has no recent quote for {ticker_symbol}.")
    frame = frame.dropna(subset=["Close"])
    if frame.empty:
        raise RuntimeError(f"Yahoo Finance returned no valid close for {ticker_symbol}.")
    latest = frame.iloc[-1]
    current = _clean_quote_number(latest.get("Close"))
    previous = None
    try:
        previous = _clean_quote_number(ticker.fast_info.get("previous_close"))
    except Exception:
        pass
    if previous is None:
        daily = ticker.history(period="5d", interval="1d", auto_adjust=False)
        if daily is not None and len(daily) >= 2:
            previous = _clean_quote_number(daily["Close"].dropna().iloc[-2])
    if previous is None:
        previous = current
    change = current - previous
    stamp = frame.index[-1].to_pydatetime()
    if timezone.is_naive(stamp):
        stamp = timezone.make_aware(stamp, timezone=timezone.get_current_timezone())
    return {
        "symbol": stock.symbol,
        "name": stock.name,
        "yahooTicker": ticker_symbol,
        "price": round(current, 4),
        "previousClose": round(previous, 4),
        "change": round(change, 4),
        "changePct": round(change / previous * 100, 4) if previous else 0,
        "volume": int(_clean_quote_number(latest.get("Volume")) or 0),
        "timestamp": stamp.isoformat(),
        "source": "Yahoo Finance via yfinance",
        "quoteType": "latest_available",
    }


def download_intraday(stock, period="1d", interval="5m"):
    """Return Yahoo intraday OHLCV bars for charting."""
    allowed = {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h"}
    periods = {"1d", "5d", "1mo", "3mo", "6mo"}
    if interval not in allowed or period not in periods:
        raise ValueError("Unsupported intraday period or interval.")
    if interval == "1m" and period not in {"1d", "5d"}:
        raise ValueError("Yahoo Finance only provides a short lookback for 1-minute bars.")
    if period in {"3mo", "6mo"} and interval not in {"60m", "1h"}:
        raise ValueError("Use 60m or 1h bars for this lookback.")
    try:
        yf = _import_yfinance()
    except ImportError as exc:
        raise RuntimeError("yfinance is not installed.") from exc
    frame = yf.Ticker(yahoo_ticker(stock)).history(period=period, interval=interval, auto_adjust=False, prepost=False)
    if frame is None or frame.empty:
        raise RuntimeError(f"No Yahoo Finance intraday data is available for {yahoo_ticker(stock)}.")
    rows = []
    for stamp, row in frame.dropna(subset=["Close"]).iterrows():
        dt = stamp.to_pydatetime()
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone=timezone.get_current_timezone())
        rows.append({
            "timestamp": dt.isoformat(),
            "open": _clean_quote_number(row.get("Open")),
            "high": _clean_quote_number(row.get("High")),
            "low": _clean_quote_number(row.get("Low")),
            "close": _clean_quote_number(row.get("Close")),
            "volume": int(_clean_quote_number(row.get("Volume")) or 0),
        })
    return rows
