import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

PROJECT_DIR = Path(__file__).resolve().parent
CACHE_DIR = PROJECT_DIR / "data" / "raw" / "cache"

DELAY = 0.5
TIMEOUT = 60
RETRIES = 3
USER_AGENT = "Parsons Data Structures student project (educational use)"

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


def _cache_path(method, url, params=None, body=None):
    key = json.dumps([method, url, params or {}, body], sort_keys=True)
    digest = hashlib.sha1(key.encode()).hexdigest()[:12]

    url_path = url.split("://", 1)[-1].split("/", 1)[-1]
    if params:
        url_path += "_" + urlencode(sorted(params.items()))
    slug = re.sub(r"[^A-Za-z0-9]+", "_", url_path).strip("_")[:80]

    return CACHE_DIR / f"{slug}__{digest}.txt"


def _fetch(method, url, params=None, body=None, delay=DELAY):
    for attempt in range(1, RETRIES + 1):
        time.sleep(delay * attempt)
        try:
            response = _session.request(method, url, params=params, json=body, timeout=TIMEOUT)
        except requests.RequestException as err:
            if attempt == RETRIES:
                raise
            print(f"retry {attempt}/{RETRIES} for {url}: {err}")
            continue

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else 10 * attempt
            time.sleep(wait)
        elif response.status_code < 500:
            response.raise_for_status()
            return response.text

        if attempt == RETRIES:
            response.raise_for_status()
        print(f"retry {attempt}/{RETRIES} for {url}: HTTP {response.status_code}")


def _cached(method, url, params=None, body=None, delay=DELAY, refresh=False):
    path = _cache_path(method, url, params, body)
    if path.exists() and not refresh:
        return path.read_text(encoding="utf-8")

    text = _fetch(method, url, params=params, body=body, delay=delay)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def cached_get(url, params=None, delay=DELAY, refresh=False):
    return _cached("GET", url, params=params, delay=delay, refresh=refresh)


def cached_post(url, body=None, params=None, delay=DELAY, refresh=False):
    return _cached("POST", url, params=params, body=body, delay=delay, refresh=refresh)


def cache_info():
    files = list(CACHE_DIR.glob("*.txt")) if CACHE_DIR.exists() else []
    size_mb = sum(f.stat().st_size for f in files) / 1e6
    print(f"{len(files)} cached responses, {size_mb:.1f} MB in {CACHE_DIR}")
