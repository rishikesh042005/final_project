import json
import mimetypes
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q, Prefetch
from django.core.cache import cache
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.template import engines
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .models import PredictionRecord, Stock, StockPrice, UserActivity, UserProfile, WatchlistItem
from .market_data import refresh_stock, technical_indicators, experimental_forecast, download_quote, download_intraday
from .stock_universe import refresh_stock_universe, get_stock_universe_status

User = get_user_model()
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_STOCKS = [
    ("RELIANCE", "Reliance Industries", 1468.35, 18.45, 1.27, 4820000),
    ("TCS", "Tata Consultancy Services", 3924.10, -22.30, -0.56, 1180000),
    ("INFY", "Infosys", 1582.75, 14.20, 0.91, 3760000),
    ("HDFCBANK", "HDFC Bank", 1765.50, 7.85, 0.45, 5030000),
    ("ICICIBANK", "ICICI Bank", 1284.60, -9.15, -0.71, 2440000),
    ("ITC", "ITC Limited", 431.25, 3.65, 0.85, 6910000),
    ("WIPRO", "Wipro", 286.80, -2.40, -0.83, 2060000),
    ("LT", "Larsen & Toubro", 3548.90, 31.70, 0.90, 860000),
    ("SBIN", "State Bank of India", 812.40, 5.90, 0.73, 4150000),
    ("BHARTIARTL", "Bharti Airtel", 1898.20, -11.50, -0.60, 1730000),
]


def frontend_page(request):
    return frontend_asset(request, "index.html")


def frontend_asset(request, asset="index.html"):
    # Serve the existing root-level frontend as-is, without copying it into Django templates.
    filename = Path(asset).name
    if filename != asset or Path(filename).suffix.lower() not in {".html", ".css", ".js"}:
        raise Http404
    file_path = PROJECT_ROOT / filename
    if not file_path.is_file():
        raise Http404
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    if file_path.suffix.lower() != ".html":
        return FileResponse(file_path.open("rb"), content_type=content_type)
    source = file_path.read_text(encoding="utf-8")
    if "</header>" in source:
        if filename == "index.html":
            import re
            source = re.sub(r'<a href="market\.html" class="sr-header-btn">.*?</a>', "", source, count=1)
        auth_navigation = '''
          <div class="site-auth-nav">
            {% if user.is_authenticated %}
              <a class="site-user-link" href="{% url 'dashboard' %}">{{ user.username }}</a>
              <form method="post" action="{% url 'logout' %}">{% csrf_token %}<button type="submit">Sign out</button></form>
            {% else %}
              <a href="{% url 'login' %}">Login</a><a class="site-signup-link" href="{% url 'signup' %}">Sign up</a>
            {% endif %}
          </div>
          {% if messages %}<div class="site-flash" role="status">{% for message in messages %}{{ message }}{% endfor %}</div>{% endif %}
        '''
        source = source.replace("</header>", auth_navigation + "</header>", 1)
    rendered = engines["django"].from_string(source).render({"user": request.user}, request=request)
    return HttpResponse(rendered, content_type=f"{content_type}; charset=utf-8")


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        display_name = request.POST.get("display_name", "").strip()
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")
        if not all((display_name, username, email, password, confirm_password)):
            messages.error(request, "Complete every field to create your account.")
        elif password != confirm_password:
            messages.error(request, "The passwords do not match.")
        elif (email_error := _email_error(email)):
            messages.error(request, email_error)
        elif User.objects.filter(username__iexact=username).exists():
            messages.error(request, "That username is already registered.")
        elif User.objects.filter(email__iexact=email).exists():
            messages.error(request, "That email address is already registered.")
        else:
            try:
                candidate_user = User(username=username, email=email, first_name=display_name.split(" ", 1)[0])
                validate_password(password, user=candidate_user)
            except ValidationError as exc:
                for error in exc.messages:
                    messages.error(request, error)
            else:
                try:
                    with transaction.atomic():
                        user = User.objects.create_user(username=username, email=email, password=password)
                        UserProfile.objects.create(user=user, display_name=display_name[:120])
                except IntegrityError:
                    messages.error(request, "That username or email address is already registered.")
                else:
                    login(request, user)
                    messages.success(request, "Your StockRiz account is ready.")
                    return redirect("dashboard")
        return render(request, "signup.html", {"form_data": {"display_name": display_name, "username": username, "email": email}})
    return render(request, "signup.html")


def user_login(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect("dashboard")
        messages.error(request, "The username or password is incorrect.")
    return render(request, "login.html", {"next": next_url})


@login_required
def dashboard(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    return render(request, "dashboard.html", {
        "profile": profile,
        "recent_predictions": request.user.predictions.select_related("stock")[:5],
        "watchlist_count": request.user.watchlist_items.count(),
        "prediction_count": request.user.predictions.count(),
    })


@require_POST
@login_required
def user_logout(request):
    logout(request)
    messages.success(request, "You have been signed out.")
    return redirect("frontend-home")


def _email_error(email):
    try:
        validate_email(email)
    except ValidationError:
        return "Enter a valid email address."
    return ""


def _json_body(request):
    try:
        return json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Request body must be valid JSON.")


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _user_required(request):
    return request.user.is_authenticated


def _stock_payload(stock):
    recent = getattr(stock, "_recent_prices", None)
    if recent is None:
        recent = list(stock.prices.order_by("-timestamp")[:2])
    latest = recent[0] if recent else None
    previous = recent[1] if len(recent) > 1 else None
    price = float(latest.price) if latest else 0
    if latest and previous:
        change = round(float(latest.price) - float(previous.price), 2)
        pct = round(change / float(previous.price) * 100, 2) if previous.price else 0
        volume = latest.volume
    else:
        change = 0
        pct = 0
        volume = latest.volume if latest else 0
    return {"symbol": stock.symbol, "name": stock.name, "price": price,
            "change": change, "changePct": pct, "volume": volume,
            "exchange": stock.exchange, "yahooTicker": stock.yahoo_ticker or stock.symbol + ".NS",
            "isDemo": stock.is_demo}


def _seed_stocks():
    for symbol, name, price, change, pct, volume in SAMPLE_STOCKS:
        stock, _ = Stock.objects.get_or_create(symbol=symbol, defaults={"name": name, "is_demo": True, "exchange": "NSE", "yahoo_ticker": symbol + ".NS"})
        if stock.name != name:
            stock.name = name
            stock.save(update_fields=["name"])
        # Do not write demonstration prices into the live-price cache.
        # A missing Yahoo quote must remain visibly unavailable, not look real.


@ensure_csrf_cookie
@require_GET
def csrf_token(request):
    return JsonResponse({"csrfToken": get_token(request)})


@require_http_methods(["GET", "POST"])
def auth_endpoint(request):
    if request.method == "GET":
        if not request.user.is_authenticated:
            return JsonResponse({"authenticated": False})
        return JsonResponse({"authenticated": True, "user": {"id": request.user.id, "username": request.user.username,
            "email": request.user.email, "displayName": getattr(getattr(request.user, "profile", None), "display_name", "")}})
    try:
        payload = _json_body(request)
    except ValueError as exc:
        return _error(str(exc))
    action = payload.get("action", "login")
    if action == "logout":
        if request.user.is_authenticated:
            logout(request)
        return JsonResponse({"authenticated": False})
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    if action == "register":
        email = str(payload.get("email", "")).strip().lower()
        if not username or not email or not password:
            return _error("Username, email, and password are required.")
        try:
            validate_email(email)
        except ValidationError:
            return _error("Enter a valid email address.")
        candidate_user = User(username=username, email=email)
        try:
            validate_password(password, user=candidate_user)
        except ValidationError as exc:
            return _error(" ".join(exc.messages))
        if User.objects.filter(username__iexact=username).exists():
            return _error("That username is already in use.")
        if User.objects.filter(email__iexact=email).exists():
            return _error("That email is already registered.")
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=username, email=email, password=password)
                UserProfile.objects.create(user=user, display_name=str(payload.get("displayName", "")).strip()[:120])
        except IntegrityError:
            return _error("That username or email is already registered.")
        login(request, user)
        return JsonResponse({"authenticated": True, "csrfToken": get_token(request), "user": {"id": user.id, "username": user.username, "email": user.email}}, status=201)
    user = authenticate(request, username=username, password=password)
    if user is None:
        return _error("Invalid username or password.", 401)
    login(request, user)
    return JsonResponse({"authenticated": True, "csrfToken": get_token(request), "user": {"id": user.id, "username": user.username, "email": user.email}})


@require_http_methods(["GET", "PATCH"])
def profile_endpoint(request):
    if not _user_required(request):
        return _error("Sign in to manage your profile.", 401)
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == "PATCH":
        try:
            data = _json_body(request)
        except ValueError as exc:
            return _error(str(exc))
        if "displayName" in data:
            profile.display_name = str(data["displayName"]).strip()[:120]
            profile.save(update_fields=["display_name"])
        if "email" in data:
            email = str(data["email"]).strip().lower()
            if User.objects.exclude(pk=request.user.pk).filter(email__iexact=email).exists():
                return _error("That email is already in use.")
            request.user.email = email
            request.user.save(update_fields=["email"])
    return JsonResponse({"username": request.user.username, "email": request.user.email, "displayName": profile.display_name})


@require_GET
def stocks_endpoint(request):
    _seed_stocks()
    query = request.GET.get("q", "").strip()
    exchange = request.GET.get("exchange", "ALL").strip().upper()
    try:
        page = max(1, int(request.GET.get("page", "1")))
        page_size = min(5000, max(1, int(request.GET.get("page_size", "50"))))
    except ValueError:
        return _error("page and page_size must be whole numbers.")
    stocks = Stock.objects.all()
    if query:
        stocks = stocks.filter(Q(symbol__icontains=query) | Q(name__icontains=query) | Q(yahoo_ticker__icontains=query))
    if exchange in {"NSE", "BSE"}:
        stocks = stocks.filter(exchange=exchange)
    elif exchange != "ALL":
        return _error("exchange must be ALL, NSE, or BSE.")
    stocks = stocks.order_by("name", "symbol").prefetch_related(
        Prefetch("prices", queryset=StockPrice.objects.order_by("-timestamp")[:2], to_attr="_recent_prices")
    )
    total = stocks.count()
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    results = [_stock_payload(stock) for stock in stocks[start:start + page_size]]
    return JsonResponse({"results": results, "total": total, "page": page,
        "page_size": page_size, "pages": pages, "exchange": exchange,
        "universe": get_stock_universe_status()})


@require_GET
def stock_universe_status_endpoint(request):
    return JsonResponse(get_stock_universe_status())


@require_POST
def refresh_stock_universe_endpoint(request):
    # Public refresh is throttled to avoid repeated downloads from exchange sites.
    if not cache.add("stockriz_universe_refresh_lock", True, timeout=300):
        return JsonResponse({"success": False, "message": "A refresh was just requested. Please wait a few minutes.",
                             "universe": get_stock_universe_status()}, status=429)
    result = refresh_stock_universe()
    return JsonResponse(result, status=200 if result.get("success") else 503)


@require_GET
def stock_detail_endpoint(request, symbol):
    _seed_stocks()
    try:
        stock = Stock.objects.get(symbol=symbol.upper())
    except Stock.DoesNotExist:
        return _error("Stock not found.", 404)
    return JsonResponse(_stock_payload(stock))


@require_GET
def history_endpoint(request, symbol):
    _seed_stocks()
    try:
        stock = Stock.objects.get(symbol=symbol.upper())
    except Stock.DoesNotExist:
        return _error("Stock not found.", 404)
    period = request.GET.get("period", "1y")
    if period not in {"1mo","3mo","6mo","1y","2y","5y","max"}:
        return _error("Unsupported history period.")
    try:
        refresh_stock(stock, period=period)
        source = "yfinance"
    except Exception as exc:
        __import__("logging").getLogger(__name__).warning("History unavailable for %s: %s", stock.symbol, exc)
        source = "database-cache"
    points = list(stock.prices.order_by("timestamp").values("timestamp", "price", "volume"))
    return JsonResponse({"symbol": stock.symbol, "source": source,
        "results": [{"timestamp": p["timestamp"].isoformat(), "price": float(p["price"]), "volume": p["volume"]} for p in points]})

@require_GET
def indicators_endpoint(request, symbol):
    _seed_stocks()
    try:
        stock = Stock.objects.get(symbol=symbol.upper())
    except Stock.DoesNotExist:
        return _error("Stock not found.", 404)
    cache_key = f"stockriz_indicators_{stock.symbol}"
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)
    try:
        refresh_stock(stock, period="1y")
    except Exception:
        pass
    values = list(stock.prices.order_by("timestamp").values_list("price", flat=True))
    if not values:
        return _error("No historical data is available for this stock.", 503)
    result = {"symbol": stock.symbol, "source": "Yahoo Finance daily history", "indicators": technical_indicators(values)}
    cache.set(cache_key, result, timeout=300)
    return JsonResponse(result)


@require_GET
def quotes_endpoint(request):
    """Fetch latest Yahoo intraday bars for up to 20 requested symbols; cache briefly."""
    from concurrent.futures import ThreadPoolExecutor
    symbols = [item.strip().upper() for item in request.GET.get("symbols", "").split(",") if item.strip()]
    if not symbols or len(symbols) > 20:
        return _error("Provide between 1 and 20 comma-separated stock symbols.")
    stocks = {item.symbol: item for item in Stock.objects.filter(symbol__in=symbols)}

    def fetch(symbol):
        stock = stocks.get(symbol)
        if not stock:
            return None, {"symbol": symbol, "error": "Stock is not in the directory."}
        cache_key = f"stockriz_yahoo_quote_{stock.symbol}"
        quote = cache.get(cache_key)
        if quote is None:
            try:
                quote = download_quote(stock)
                cache.set(cache_key, quote, timeout=25)
            except Exception as exc:
                return None, {"symbol": symbol, "error": str(exc)[:240]}
        return quote, None

    results, errors = [], []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for quote, error in pool.map(fetch, symbols):
            if quote:
                results.append(quote)
            if error:
                errors.append(error)
    return JsonResponse({
        "source": "Yahoo Finance via yfinance",
        "quoteType": "latest_available_not_exchange_stream",
        "serverTime": timezone.now().isoformat(),
        "results": results,
        "errors": errors,
        "refreshAfterSeconds": 30,
    })


@require_GET
def indices_endpoint(request):
    """Fetch live/latest available Yahoo quotes for major Indian indices."""
    from types import SimpleNamespace
    from .market_data import download_quote
    index_defs = [
        ("NIFTY50", "Nifty 50", "^NSEI"),
        ("SENSEX", "BSE Sensex", "^BSESN"),
        ("BANKNIFTY", "Nifty Bank", "^NSEBANK"),
        ("NIFTYIT", "Nifty IT", "^CNXIT"),
    ]
    results, errors = [], []
    for symbol, name, ticker in index_defs:
        key = f"stockriz_yahoo_index_{symbol}"
        quote = cache.get(key)
        if quote is None:
            try:
                quote = download_quote(SimpleNamespace(symbol=symbol, name=name, yahoo_ticker=ticker))
                cache.set(key, quote, timeout=25)
            except Exception as exc:
                errors.append({"symbol": symbol, "error": str(exc)[:240]})
                continue
        results.append(quote)
    return JsonResponse({"source": "Yahoo Finance via yfinance", "results": results, "errors": errors,
                         "serverTime": timezone.now().isoformat(), "refreshAfterSeconds": 30})


@require_GET
def intraday_endpoint(request, symbol):
    _seed_stocks()
    try:
        stock = Stock.objects.get(symbol=symbol.upper())
    except Stock.DoesNotExist:
        return _error("Stock not found.", 404)
    period = request.GET.get("period", "1d")
    interval = request.GET.get("interval", "5m")
    key = f"stockriz_intraday_{stock.symbol}_{period}_{interval}"
    rows = cache.get(key)
    if rows is None:
        try:
            rows = download_intraday(stock, period=period, interval=interval)
            cache.set(key, rows, timeout=30)
        except Exception as exc:
            return _error(f"Yahoo Finance intraday data unavailable: {exc}", 503)
    return JsonResponse({"symbol": stock.symbol, "ticker": stock.yahoo_ticker or stock.symbol + ".NS",
                         "source": "Yahoo Finance via yfinance", "period": period, "interval": interval,
                         "quoteType": "latest_available_not_exchange_stream", "results": rows,
                         "serverTime": timezone.now().isoformat()})


@require_GET
def index_history_endpoint(request):
    from .market_data import yahoo_ticker
    mapping = {"NIFTY50": "^NSEI", "SENSEX": "^BSESN", "BANKNIFTY": "^NSEBANK", "NIFTYIT": "^CNXIT"}
    symbol = request.GET.get("symbol", "NIFTY50").upper()
    if symbol not in mapping:
        return _error("Unsupported index symbol.")
    period, interval = request.GET.get("period", "1d"), request.GET.get("interval", "5m")
    if period not in {"1d", "5d", "1mo", "3mo", "6mo"} or interval not in {"1m", "5m", "15m", "30m", "60m", "1h", "1d"}:
        return _error("Unsupported index history period or interval.")
    key = f"stockriz_index_history_{symbol}_{period}_{interval}"
    rows = cache.get(key)
    if rows is None:
        try:
            from .ssl_certs import configure_system_ca_bundle
            configure_system_ca_bundle()
            import yfinance as yf
            frame = yf.Ticker(mapping[symbol]).history(period=period, interval=interval, auto_adjust=False)
            if frame is None or frame.empty:
                raise RuntimeError("No intraday index data was returned.")
            rows = []
            for stamp, row in frame.dropna(subset=["Close"]).iterrows():
                dt = stamp.to_pydatetime()
                if timezone.is_naive(dt):
                    dt = timezone.make_aware(dt, timezone=timezone.get_current_timezone())
                rows.append({"timestamp": dt.isoformat(), "open": float(row["Open"]), "high": float(row["High"]),
                             "low": float(row["Low"]), "close": float(row["Close"]), "volume": int(row.get("Volume", 0) or 0)})
            cache.set(key, rows, timeout=30)
        except Exception as exc:
            return _error(f"Yahoo Finance index data unavailable: {exc}", 503)
    return JsonResponse({"symbol": symbol, "source": "Yahoo Finance via yfinance", "results": rows,
                         "serverTime": timezone.now().isoformat()})


@require_http_methods(["GET", "POST", "DELETE"])
def watchlist_endpoint(request):
    if not _user_required(request):
        return _error("Sign in to use a saved watchlist.", 401)
    _seed_stocks()
    if request.method == "GET":
        return JsonResponse({"results": [_stock_payload(item.stock) for item in request.user.watchlist_items.select_related("stock")]})
    if request.method == "DELETE":
        symbol = request.GET.get("symbol", "").upper()
        request.user.watchlist_items.filter(stock_id=symbol).delete()
        UserActivity.objects.create(user=request.user, action="watchlist.remove", details={"symbol": symbol})
        return JsonResponse({"removed": symbol})
    try:
        symbol = str(_json_body(request).get("symbol", "")).upper()
        stock = Stock.objects.get(symbol=symbol)
        _, created = WatchlistItem.objects.get_or_create(user=request.user, stock=stock)
    except (ValueError, Stock.DoesNotExist) as exc:
        return _error(str(exc) or "Stock not found.", 404 if isinstance(exc, Stock.DoesNotExist) else 400)
    if created:
        UserActivity.objects.create(user=request.user, action="watchlist.add", details={"symbol": symbol})
    return JsonResponse({"symbol": symbol, "added": created}, status=201 if created else 200)


@require_http_methods(["GET", "POST"])
def predictions_endpoint(request):
    if request.method == "GET":
        if not _user_required(request):
            return _error("Sign in to view prediction history.", 401)
        history = request.user.predictions.select_related("stock")[:100]
        return JsonResponse({"results": [{"id": p.id, "symbol": p.stock_id, "horizonDays": p.horizon_days,
            "referencePrice": float(p.reference_price), "predictedPrice": float(p.predicted_price),
            "changePercent": float(p.change_percent), "signal": p.signal, "createdAt": p.created_at.isoformat()} for p in history]})
    try:
        data = _json_body(request)
        symbol = str(data.get("symbol", "")).upper()
        days = int(data.get("horizonDays", 5))
        if not 1 <= days <= 30:
            return _error("Forecast horizon must be between 1 and 30 trading days.")
        stock = Stock.objects.get(symbol=symbol)
    except (ValueError, TypeError, Stock.DoesNotExist):
        return _error("A valid stock symbol and horizon are required.", 404)
    try:
        refresh_stock(stock, period="2y")
        prices = list(stock.prices.order_by("timestamp").values_list("price", flat=True))
        result = experimental_forecast(prices, days)
    except Exception as exc:
        return _error(f"Forecast unavailable: {exc}", 503)
    reference = Decimal(str(result["referencePrice"]))
    predicted = Decimal(str(result["predictedPrice"]))
    change_pct = Decimal(str(result["changePercent"]))
    signal = "Bullish" if change_pct > Decimal("0.35") else "Bearish" if change_pct < Decimal("-0.35") else "Neutral"
    record = PredictionRecord.objects.create(user=request.user if request.user.is_authenticated else None, stock=stock,
        horizon_days=days, reference_price=reference, predicted_price=predicted,
        change_percent=change_pct, signal=signal)
    if request.user.is_authenticated:
        UserActivity.objects.create(user=request.user, action="prediction.create", details={"symbol": symbol, "horizonDays": days})
    return JsonResponse({"id": record.id, "symbol": symbol, "horizonDays": days, **result,
        "signal": signal, "createdAt": record.created_at.isoformat(), "isDemo": False,
        "message": "Experimental machine-learning scenario, not investment advice or a reliable prediction."}, status=201)
