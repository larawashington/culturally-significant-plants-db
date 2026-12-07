"""Shared network helpers for the ethnobotany notebooks.

Every request goes through `cached_get` / `cached_post`:

* The raw response body is saved to `data/raw/cache/` the first time.
* Later calls with the same request read the file instead of hitting the site
  (so re-running a notebook is fast, offline-safe, and polite).
* Real network hits wait `DELAY` seconds first and retry on timeouts / 5xx.

Both functions return the response body as a **string**. You decide how to
parse it: `json.loads(text)` for JSON, `pd.read_csv(io.StringIO(text))` for CSV,
`BeautifulSoup(text, "html.parser")` for HTML.

To force a fresh download, delete the matching file in `data/raw/cache/`
(or the whole folder).
"""

import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

PROJECT_DIR = Path(__file__).resolve().parent
CACHE_DIR = PROJECT_DIR / "data" / "raw" / "cache"

DELAY = 0.5          # seconds to wait before each real network request
TIMEOUT = 60         # seconds before giving up on one attempt
RETRIES = 3          # attempts per request
USER_AGENT = "Parsons Data Structures student project (educational use)"

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


def _cache_path(method, url, params=None, body=None):
    """Build a readable, unique filename for one request.

    Readable part: the URL path turned into a slug, e.g. `api_PlantProfile`.
    Unique part: a short hash of method + URL + params + body, so
    `PlantProfile?symbol=ACMI2` and `?symbol=RHTR` get different files.
    """
    key = json.dumps([method, url, params or {}, body], sort_keys=True)
    digest = hashlib.sha1(key.encode()).hexdigest()[:12]
    path_part = url.split("://", 1)[-1].split("/", 1)[-1]
    if params:
        path_part += "_" + urlencode(sorted(params.items()))
    slug = re.sub(r"[^A-Za-z0-9]+", "_", path_part).strip("_")[:80]
    return CACHE_DIR / f"{slug}__{digest}.txt"


def _fetch(method, url, params=None, body=None, delay=DELAY, raw=False, retries=RETRIES, timeout=TIMEOUT):
    """Do the real request with a polite delay and simple retries."""
    last_error = None
    for attempt in range(1, retries + 1):
        time.sleep(delay * attempt)  # back off a bit more on each retry
        try:
            if method == "GET":
                r = _session.get(url, params=params, timeout=timeout)
            else:
                r = _session.post(url, params=params, json=body, timeout=timeout)
            if r.status_code == 429:  # rate-limited: wait as asked, then retry
                wait = r.headers.get("Retry-After", "")
                time.sleep(int(wait) if wait.isdigit() else 10 * attempt)
                raise requests.HTTPError(f"server error {r.status_code}", response=r)
            if r.status_code >= 500:
                raise requests.HTTPError(f"server error {r.status_code}", response=r)
            r.raise_for_status()  # other 4xx: our mistake, retrying won't help
            return r.content if raw else r.text
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
            last_error = e
            is_client_error = (
                isinstance(e, requests.HTTPError)
                and e.response is not None
                and 400 <= e.response.status_code < 500
                and e.response.status_code != 429
            )
            if is_client_error:
                raise
            print(f"  retry {attempt}/{retries} for {url}: {e}")
    raise last_error


def _cached(method, url, params=None, body=None, delay=DELAY, refresh=False):
    path = _cache_path(method, url, params, body)
    if path.exists() and not refresh:
        return path.read_text(encoding="utf-8")
    text = _fetch(method, url, params=params, body=body, delay=delay)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def cached_get(url, params=None, delay=DELAY, refresh=False):
    """GET `url` (with optional query `params` dict) and return the body as text.

    >>> text = cached_get("https://example.org/api/thing", params={"id": 3})
    """
    return _cached("GET", url, params=params, delay=delay, refresh=refresh)


def cached_post(url, body=None, params=None, delay=DELAY, refresh=False):
    """POST a JSON `body` dict to `url` and return the response body as text.

    >>> text = cached_post("https://example.org/api/search", body={"q": "oak"})
    """
    return _cached("POST", url, params=params, body=body, delay=delay, refresh=refresh)


def download(url, dest, delay=DELAY, refresh=False, retries=RETRIES, timeout=TIMEOUT):
    """Save a binary file (e.g. an image) at `url` to `dest` once; later calls reuse it.

    >>> path = download("https://example.org/a.jpg", "data/images/a.jpg")
    """
    dest = Path(dest)
    if dest.exists() and not refresh:
        return dest
    content = _fetch("GET", url, delay=delay, raw=True, retries=retries, timeout=timeout)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    return dest


def cache_info():
    """Print how many responses are cached and how much disk they use."""
    files = list(CACHE_DIR.glob("*.txt")) if CACHE_DIR.exists() else []
    size_mb = sum(f.stat().st_size for f in files) / 1e6
    print(f"{len(files)} cached responses, {size_mb:.1f} MB in {CACHE_DIR}")
