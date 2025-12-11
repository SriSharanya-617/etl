#!/usr/bin/env python3
"""
extract.py
Fetch Live Delivery API and Route Traffic API, save raw responses to data/raw/,
with timestamped filenames, retry logic (max 3 retries), and logging.
"""

import os
import json
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ========== CONFIG ==========
RAW_DATA_DIR = Path("data/raw")
LOG_DIR = Path("logs")
LOG_FILE = LOG_DIR / "extract.log"

# API endpoints
LIVE_DELIVERY_URL = "https://api.swiftshipexpress.in/v1/deliveries/live"
ROUTE_TRAFFIC_URL = "https://api.swiftshipexpress.in/v1/traffic/routes"

# Timeout and retries
REQUEST_TIMEOUT_SEC = 15
MAX_RETRIES = 3
BACKOFF_FACTOR = 1  # exponential backoff: 1s, 2s, 4s...
STATUS_FORCELIST = (429, 500, 502, 503, 504)

# Optional headers (add auth token here if required)
HEADERS = {
    "Accept": "application/json",
    # "Authorization": "Bearer YOUR_TOKEN_HERE"
}
# ============================

# Ensure directories exist
RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Configure logging
logger = logging.getLogger("extract")
logger.setLevel(logging.INFO)
handler = RotatingFileHandler(LOG_FILE, maxBytes=5_000_000, backupCount=5, encoding="utf-8")
formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s - %(message)s")
handler.setFormatter(formatter)
logger.addHandler(handler)

# Also print to console at INFO
console = logging.StreamHandler()
console.setFormatter(formatter)
logger.addHandler(console)


def build_session(max_retries: int = MAX_RETRIES, backoff_factor: float = BACKOFF_FACTOR) -> requests.Session:
    """Create a requests Session with retry strategy."""
    session = requests.Session()
    retry = Retry(
        total=max_retries,
        read=max_retries,
        connect=max_retries,
        backoff_factor=backoff_factor,
        status_forcelist=STATUS_FORCELIST,
        allowed_methods=frozenset(["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"]),
        raise_on_status=False,  # we will handle HTTP status explicitly
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def timestamped_filename(prefix: str, ext: str = "json") -> str:
    """Return an ISO timestamped filename safe for filesystem."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    # Example: deliveries_live_20251211T093021Z.json
    return f"{prefix}_{ts}.{ext}"


def save_raw_response(raw_dir: Path, prefix: str, content: Any) -> Path:
    """Save JSON-able content to a timestamped file and return the path."""
    filename = timestamped_filename(prefix)
    filepath = raw_dir / filename
    # Pretty-print JSON for readability
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=False, indent=2)
    logger.info("Saved raw response: %s", filepath.as_posix())
    return filepath


def fetch_api(session: requests.Session, url: str, params: Optional[Dict] = None, headers: Optional[Dict] = None) -> Dict:
    """Fetch an API endpoint and return parsed JSON. Raises on fatal errors."""
    headers = headers or HEADERS
    logger.info("Requesting URL: %s params=%s", url, params)
    try:
        resp = session.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT_SEC)
    except requests.RequestException as e:
        # network error, DNS, connection timeout, etc.
        logger.error("Network error when calling %s: %s", url, str(e))
        raise

    # Log status codes and body length for auditing (don't log full body here)
    logger.info("Received status %s from %s (content-length=%s)", resp.status_code, url, resp.headers.get("Content-Length"))

    # Try to parse JSON; if parsing fails we still save raw text
    try:
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or resp.text.strip().startswith(("{", "[")):
            data = resp.json()
        else:
            # fallback: return a single key with raw text
            data = {"raw_text": resp.text}
    except ValueError as e:
        # JSON decode error
        logger.error("JSON parse error from %s: %s", url, str(e))
        data = {"raw_text": resp.text}

    # If HTTP error status code, attach error info and still return content
    if resp.status_code >= 400:
        logger.error("HTTP error %s from %s: %s", resp.status_code, url, resp.text[:400])
        # You may raise here if you don't want to continue on HTTP errors
        # raise requests.HTTPError(f"HTTP {resp.status_code} for {url}: {resp.text[:300]}")
    return {"status_code": resp.status_code, "url": url, "body": data, "headers": dict(resp.headers)}


def extract_all():
    session = build_session()

    # 1) Live Delivery Data
    try:
        deliveries_response = fetch_api(session, LIVE_DELIVERY_URL)
        save_raw_response(RAW_DATA_DIR, "deliveries_live", deliveries_response)
    except Exception as e:
        logger.exception("Failed to fetch or save Live Delivery API: %s", e)

    # 2) Route Traffic Data
    try:
        traffic_response = fetch_api(session, ROUTE_TRAFFIC_URL)
        save_raw_response(RAW_DATA_DIR, "traffic_routes", traffic_response)
    except Exception as e:
        logger.exception("Failed to fetch or save Route Traffic API: %s", e)


if __name__ == "__main__":
    logger.info("Starting extraction run")
    extract_all()
    logger.info("Extraction run completed")
