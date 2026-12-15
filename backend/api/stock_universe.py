"""Refresh StockRiz's directory from exchange-published security files."""
import csv
import io
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.db import transaction
from .models import Stock
from .ssl_certs import get_requests_session

logger = logging.getLogger(__name__)
STATUS_FILE = Path(settings.BASE_DIR) / "stock_universe_status.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122 Safari/537.36",
    "Accept": "text/csv,text/plain,application/octet-stream,*/*",
    "Referer": "https://www.nseindia.com/",
}
SOURCES = {
    "NSE": ["https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv", "https://archives.nseindia.com/content/equities/EQUITY_L.csv"],
    "NSE_SME": ["https://nsearchives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv", "https://www.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv"],
    "BSE": ["https://www.bseindia.com/downloads1/Equity.csv"],
}


def _status():
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"last_attempt": None, "last_success": None, "counts": {}, "message": "Stock directory has not been refreshed yet."}


def get_stock_universe_status():
    return _status()


def _download(url):
    response = get_requests_session().get(url, headers=HEADERS, timeout=25)
    response.raise_for_status()
    content = response.content
    if len(content) < 100 or b"<html" in content[:500].lower():
        raise ValueError("The exchange returned an HTML/block page instead of CSV.")
    return content.decode("utf-8-sig", errors="replace")


def _rows(content):
    try:
        dialect = csv.Sniffer().sniff(content[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return list(csv.DictReader(io.StringIO(content), dialect=dialect))


def _get(row, *names):
    normalized = {re.sub(r"[^a-z0-9]", "", str(k).lower()): str(v or "").strip() for k, v in row.items()}
    for name in names:
        value = normalized.get(re.sub(r"[^a-z0-9]", "", name.lower()))
        if value:
            return value
    return ""


def _download_first(urls):
    failures = []
    for url in urls:
        try:
            return _download(url), url
        except Exception as exc:
            failures.append(f"{url}: {exc}")
            logger.warning("Stock source failed: %s", failures[-1])
    raise RuntimeError("; ".join(failures))


def _nse_records(content):
    records = []
    for row in _rows(content):
        symbol = _get(row, "SYMBOL")
        name = _get(row, "NAME OF COMPANY", "COMPANY NAME", "NAME")
        series = _get(row, "SERIES").upper()
        if not symbol or not name or (series and series not in {"EQ", "BE", "BZ", "SM", "ST", "SZ"}):
            continue
        symbol = re.sub(r"\s+", "", symbol).upper()
        if symbol in {"SYMBOL", "TOTAL"}:
            continue
        records.append({"symbol": symbol[:20], "name": name[:160], "exchange": "NSE", "yahoo_ticker": f"{symbol}.NS"[:32]})
    return records


def _bse_records(content):
    records = []
    for row in _rows(content):
        code = _get(row, "SCRIP CODE", "SC_CODE", "SCRIP_CD", "SECURITY CODE")
        symbol = _get(row, "SECURITY ID", "SC_NAME", "SCRIP ID", "SYMBOL")
        name = _get(row, "ISSUER NAME", "SCRIP NAME", "SECURITY NAME", "SC_NAME", "NAME", "COMPANY NAME")
        raw = (code or symbol).strip().upper()
        if not raw or raw in {"SCRIP CODE", "SC_CODE"}:
            continue
        key = re.sub(r"[^A-Z0-9]", "", raw)
        if not key:
            continue
        key = key if key.isdigit() else f"BSE_{key}"
        yahoo = f"{raw}.BO" if raw.isdigit() else f"{(symbol or raw)}.BO"
        records.append({"symbol": key[:20], "name": (name or symbol or raw)[:160], "exchange": "BSE", "yahoo_ticker": yahoo[:32]})
    return records


def refresh_stock_universe():
    status = _status()
    now = datetime.now(timezone.utc).isoformat()
    status["last_attempt"] = now
    errors, records = [], []
    try:
        content, source = _download_first(SOURCES["NSE"])
        main = _nse_records(content)
        if not main:
            raise ValueError("NSE CSV downloaded but no equity rows were recognized.")
        records.extend(main)
        status["nse_source"], status["nse_count"] = source, len(main)
    except Exception as exc:
        errors.append(f"NSE: {exc}")
    try:
        content, source = _download_first(SOURCES["NSE_SME"])
        sme = _nse_records(content)
        seen = {item["symbol"] for item in records}
        records.extend(item for item in sme if item["symbol"] not in seen)
        status["sme_source"], status["sme_count"] = source, len(sme)
    except Exception as exc:
        errors.append(f"NSE SME: {exc}")
    try:
        content, source = _download_first(SOURCES["BSE"])
        bse = _bse_records(content)
        if not bse:
            raise ValueError("BSE CSV downloaded but its columns were not recognized.")
        records.extend(bse)
        status["bse_source"], status["bse_count"] = source, len(bse)
    except Exception as exc:
        errors.append(f"BSE: {exc}")

    if not records:
        status.update({"message": "Refresh failed; keeping the saved stock directory.", "errors": errors})
        STATUS_FILE.write_text(json.dumps(status, indent=2), encoding="utf-8")
        return {"success": False, **status}

    deduped = {}
    for item in records:
        deduped[item["symbol"]] = item
    unique_records = list(deduped.values())

    counts = {"NSE": 0, "BSE": 0}
    stock_objs = []
    for item in unique_records:
        stock_objs.append(Stock(
            symbol=item["symbol"],
            name=item["name"],
            exchange=item["exchange"],
            yahoo_ticker=item["yahoo_ticker"],
            is_demo=False,
        ))
        counts[item["exchange"]] += 1

    with transaction.atomic():
        Stock.objects.bulk_create(
            stock_objs,
            batch_size=500,
            update_conflicts=True,
            unique_fields=["symbol"],
            update_fields=["name", "exchange", "yahoo_ticker", "is_demo"],
        )
    status.update({"last_success": now, "counts": counts, "total_imported": len(unique_records),
                   "message": "Stock directory refreshed." if not errors else "Directory refreshed with source limitations.", "errors": errors})
    STATUS_FILE.write_text(json.dumps(status, indent=2), encoding="utf-8")
    return {"success": True, **status}
