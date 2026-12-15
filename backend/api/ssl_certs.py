"""Bridge Windows trusted root CAs for curl_cffi (yfinance) and requests."""
from functools import lru_cache
import logging
import os
from pathlib import Path
import ssl
import sys
import tempfile

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def configure_system_ca_bundle():
    """Ensure OpenSSL/libcurl clients trust OS-trusted root CAs on Windows."""
    existing = (
        os.environ.get("CURL_CA_BUNDLE")
        or os.environ.get("SSL_CERT_FILE")
        or os.environ.get("REQUESTS_CA_BUNDLE")
    )
    if existing:
        return existing

    if sys.platform != "win32":
        return None

    parts = []
    try:
        import certifi
        certifi_path = Path(certifi.where())
        if certifi_path.is_file():
            parts.append(certifi_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.debug("Could not read certifi CA bundle: %s", exc)

    try:
        for der, encoding, trust in ssl.enum_certificates("ROOT"):
            if encoding == "x509_asn" and trust:
                parts.append(ssl.DER_cert_to_PEM_cert(der))
    except Exception as exc:
        logger.debug("Could not enumerate Windows ROOT certificates: %s", exc)

    if not parts:
        return None

    bundle_text = "\n".join(parts)
    bundle_path = Path(tempfile.gettempdir()) / "stockriz_ca_bundle.pem"
    try:
        if not bundle_path.is_file() or bundle_path.read_text(encoding="utf-8") != bundle_text:
            bundle_path.write_text(bundle_text, encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not write combined CA bundle: %s", exc)
        return None

    bundle_str = str(bundle_path)
    os.environ.setdefault("CURL_CA_BUNDLE", bundle_str)
    os.environ.setdefault("SSL_CERT_FILE", bundle_str)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", bundle_str)
    return bundle_str


def get_requests_session():
    """Return a requests.Session that verifies HTTPS against the combined CA bundle."""
    import requests
    from requests.adapters import HTTPAdapter

    ca_bundle = configure_system_ca_bundle()
    session = requests.Session()
    if ca_bundle:
        class _SystemCAHttpAdapter(HTTPAdapter):
            def init_poolmanager(self, *args, **kwargs):
                ctx = ssl.create_default_context(cafile=ca_bundle)
                # Some enterprise inspection root CAs omit critical Basic Constraints.
                ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
                kwargs["ssl_context"] = ctx
                return super().init_poolmanager(*args, **kwargs)

        session.mount("https://", _SystemCAHttpAdapter())
    return session
