"""Minimal STAC client. Plain REST over `requests` -- avoids pip-installing
pystac-client into the QGIS app bundle (which QGIS updates would wipe)."""
from __future__ import annotations
import re
import time
import requests

EARTH_SEARCH = "https://earth-search.aws.element84.com/v1"
PLANETARY    = "https://planetarycomputer.microsoft.com/api/stac/v1"
PC_SIGN      = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"

_session = requests.Session()
_session.headers["User-Agent"] = "geo-portfolio/1.0"


def _rfc3339(dt: str) -> str:
    """Expand bare dates to full RFC3339. Earth Search rejects 'YYYY-MM-DD'.
    Accepts 'A/B' ranges, open ends ('..'), and passes through full timestamps.
    A single date means the whole day: as one instant it would only match a scene
    acquired at exactly midnight, i.e. nothing."""
    def one(v, end=False):
        v = v.strip()
        if v in ("", "..", None):
            return ".."
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            return v + ("T23:59:59Z" if end else "T00:00:00Z")
        if v.endswith("Z") or "+" in v[10:]:
            return v
        return v + "Z"
    if "/" in dt:
        a, b = dt.split("/", 1)
        return f"{one(a)}/{one(b, end=True)}"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", dt.strip()):
        return f"{one(dt)}/{one(dt, end=True)}"
    return one(dt)


def search(endpoint, collections, bbox=None, datetime=None,
           limit=100, query=None, max_items=500, intersects=None):
    """POST /search with pagination. Returns a list of STAC item dicts."""
    body = {"collections": list(collections), "limit": limit}
    if bbox:       body["bbox"] = list(bbox)
    if datetime:   body["datetime"] = _rfc3339(datetime)
    if query:      body["query"] = query
    if intersects: body["intersects"] = intersects

    url, items = f"{endpoint.rstrip('/')}/search", []
    while url and len(items) < max_items:
        r = _session.post(url, json=body, timeout=90)
        r.raise_for_status()
        page = r.json()
        items.extend(page.get("features", []))
        # follow rel=next (POST-style paging carries a merge body)
        url = None
        for link in page.get("links", []):
            if link.get("rel") == "next":
                url = link["href"]
                if link.get("body"):
                    body = {**body, **link["body"]}
                break
    return items[:max_items]


def sign(href: str, retries: int = 5) -> str:
    """Sign a Planetary Computer blob URL (anonymous, rate-limited).

    Retries on transient failures. The signing endpoint returns 502/503/504 and
    429 under load, and a long fetch WILL hit one eventually -- a single 504
    should not destroy an hour of downloading.
    """
    if "blob.core.windows.net" not in href:
        return href
    delay = 2.0
    last = None
    for attempt in range(retries):
        try:
            r = _session.get(PC_SIGN, params={"href": href}, timeout=60)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"{r.status_code} transient", response=r)
            r.raise_for_status()
            return r.json()["href"]
        except (requests.HTTPError, requests.ConnectionError, requests.Timeout) as e:
            last = e
            if attempt == retries - 1:
                break
            time.sleep(delay)
            delay = min(delay * 2, 30.0)
    raise RuntimeError(f"sign failed after {retries} attempts: {last}")


def vsicurl(href: str) -> str:
    """Wrap an https href for GDAL streaming access."""
    return "/vsicurl/" + href[len("/vsicurl/"):] if href.startswith("/vsicurl/") else "/vsicurl/" + href


def summarize(items, props=()):
    """One line per item -- id, datetime, plus requested properties."""
    out = []
    for it in items:
        p = it.get("properties", {})
        extra = " ".join(f"{k}={p.get(k)}" for k in props)
        out.append(f"{p.get('datetime','?')[:10]}  {it['id'][:52]:52s} {extra}")
    return out
