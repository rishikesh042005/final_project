"""Exchange listing refresh with official sources and CSV fallback."""
import csv
import io
import logging
import re
import zipfile
from urllib.parse import urljoin

from django.utils import timezone

from .models import Stock, UniverseRefresh

logger = logging.getLogger(__name__)
NSE_PAGE = "https://www.nseindia.com/market-data/securities-available-for-trading"
NSE_CSV = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
BSE_MASTER_PAGE = "https://www.bseindia.com/members/index.aspx"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; StockRiz/1.0)", "Accept": "text/csv,application/zip,*/*"}


def _download(url, timeout=12):
    from .ssl_certs import get_requests_session
    response = get_requests_session().get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return response


def _nse_rows():
    """Read current NSE equity directory; discover current CSV link if direct URL moves."""
    candidates = [NSE_CSV]
    last_error = None
    tried = set()
    for url in candidates:
        if url in tried:
            continue
        tried.add(url)
        try:
            text = _download(url).content.decode("utf-8-sig", errors="replace")
            reader = csv.DictReader(io.StringIO(text))
            if not reader.fieldnames or not any("symbol" in h.lower() for h in reader.fieldnames):
                raise ValueError("NSE response did not contain the expected CSV header")
            for row in reader:
                normalized = {re.sub(r"[^a-z0-9]", "", (k or "").lower()): (v or "").strip() for k, v in row.items()}
                symbol = normalized.get("symbol", "").upper()
                name = normalized.get("nameofcompany") or normalized.get("companyname") or normalized.get("name") or symbol
                series = normalized.get("series", "EQ").upper()
                if symbol and series in {"EQ", "BE", "BZ", "SM", "ST", "SZ"}:
                    yield {"symbol": symbol, "name": name, "exchange": "NSE", "yahoo_ticker": symbol + ".NS"}
            return
        except Exception as exc:
            last_error = exc
            if url == NSE_CSV:
                try:
                    page = _download(NSE_PAGE, timeout=12).text
                    links = re.findall(r'href=["\']([^"\']+\.csv(?:\?[^"\']*)?)["\']', page, re.I)
                    candidates.extend(urljoin(NSE_PAGE, link) for link in links if "equity" in link.lower())
                except Exception as page_exc:
                    logger.info("NSE listing-page discovery failed: %s", page_exc)
    raise RuntimeError(f"NSE listing download failed: {last_error}")


def _bse_rows():
    """Discover BSE's official equity scrip master link on its members page."""
    try:
        page = _download(BSE_MASTER_PAGE).text
        hrefs = re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>[^<]*SCRIP\.ZIP', page, re.I)
        if not hrefs:
            hrefs = re.findall(r'href=["\']([^"\']*SCRIP[^"\']*\.zip[^"\']*)["\']', page, re.I)
        if not hrefs:
            raise RuntimeError("BSE did not expose its SCRIP.ZIP link")
        response = _download(urljoin(BSE_MASTER_PAGE, hrefs[0]))
        payload = response.content
        if not zipfile.is_zipfile(io.BytesIO(payload)):
            raise RuntimeError("BSE SCRIP.ZIP response was not a ZIP file")
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            member = next((name for name in archive.namelist() if name.lower().endswith((".csv", ".txt"))), None)
            if not member:
                raise RuntimeError("BSE master ZIP contained no CSV/TXT file")
            text = archive.read(member).decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            normalized = {re.sub(r"[^a-z0-9]", "", (k or "").lower()): (v or "").strip() for k, v in row.items()}
            code = normalized.get("scripcode", "")
            name = normalized.get("scripname", "") or normalized.get("companyname", "")
            kind = normalized.get("securitytypeflag", "EQ").upper()
            if code.isdigit() and name and kind in {"EQ", "EQUITY", ""}:
                yield {"symbol": f"BSE-{code}", "name": name, "exchange": "BSE", "yahoo_ticker": f"{code}.BO"}
    except Exception as exc:
        raise RuntimeError(f"BSE listing download failed: {exc}") from exc


def refresh_universe(force=False):
    """Refresh once daily by default. Failed exchanges retain their previous data."""
    state, _ = UniverseRefresh.objects.get_or_create(pk=1)
    if not force and state.last_attempt and (timezone.now() - state.last_attempt).total_seconds() < 86400:
        return state
    state.last_attempt = timezone.now()
    state.save(update_fields=["last_attempt"])
    sources = (("NSE", _nse_rows), ("BSE", _bse_rows))
    results, errors = {}, []
    for exchange, source in sources:
        try:
            rows = list(source())
            if len(rows) < 10:
                raise RuntimeError(f"Only {len(rows)} listings received; keeping prior {exchange} records")
            for row in rows:
                existing = Stock.objects.filter(symbol=row["symbol"], is_demo=True).first()
                if existing:
                    existing.prices.all().delete()
                Stock.objects.update_or_create(symbol=row["symbol"], defaults={**row, "is_demo": False})
            results[exchange] = len(rows)
        except Exception as exc:
            errors.append(str(exc))
            logger.warning("%s universe refresh failed: %s", exchange, exc)
    state.nse_count = results.get("NSE", Stock.objects.filter(exchange="NSE").count())
    state.bse_count = results.get("BSE", Stock.objects.filter(exchange="BSE").count())
    state.last_success = timezone.now() if results else state.last_success
    state.status = "success" if not errors else ("partial" if results else "error")
    state.message = " ".join(errors) if errors else "Exchange directories refreshed successfully."
    state.save()
    return state


def import_universe_csv(file_obj, exchange=""):
    reader = csv.DictReader(io.TextIOWrapper(file_obj, encoding="utf-8-sig", errors="replace", newline=""))
    if not reader.fieldnames:
        raise ValueError("CSV must have a header row.")
    count = 0
    for row in reader:
        data = {re.sub(r"[^a-z0-9]", "", (k or "").lower()): (v or "").strip() for k, v in row.items()}
        raw = (data.get("symbol") or data.get("tradingsymbol") or data.get("scripcode") or data.get("securitycode") or "").upper()
        name = data.get("name") or data.get("nameofcompany") or data.get("scripname") or data.get("companyname") or raw
        market = (data.get("exchange") or exchange or "NSE").upper()
        if not raw or market not in {"NSE", "BSE"}:
            continue
        series = data.get("series", "").upper()
        security_type = data.get("securitytypeflag", "EQ").upper()
        if market == "NSE" and series and series not in {"EQ", "BE", "BZ", "SM", "ST", "SZ"}:
            continue
        if market == "BSE" and security_type and security_type not in {"EQ", "EQUITY"}:
            continue
        symbol = raw if market == "NSE" else (raw if raw.startswith("BSE-") else f"BSE-{raw}")
        ticker = data.get("yahooticker") or (raw + (".NS" if market == "NSE" else ".BO"))
        existing = Stock.objects.filter(symbol=symbol, is_demo=True).first()
        if existing:
            existing.prices.all().delete()
        Stock.objects.update_or_create(symbol=symbol, defaults={"name": name, "exchange": market, "yahoo_ticker": ticker, "is_demo": False})
        count += 1
    return count
