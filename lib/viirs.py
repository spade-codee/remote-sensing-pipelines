"""VIIRS DNB nightly radiance from the public `globalnightlight` S3 bucket.

Why this source: NASA's Black Marble (VNP46A2) is the better product -- gap
filled and moonlight corrected -- but it sits behind an Earthdata login. This
bucket is open, and the granules are georeferenced COGs (WGS84, 15 arcsec,
tiled with overviews), so they can be read windowed over /vsicurl/ exactly like
Sentinel-1.

The trade: these are RAW radiance. No lunar correction, no cloud mask. Both
have to be handled downstream rather than assumed away -- see 02-grid/README.
"""
from __future__ import annotations
import re, os, math, time
import requests
from osgeo import gdal

gdal.UseExceptions()
BUCKET = "https://globalnightlight.s3.amazonaws.com/"
_session = requests.Session()

CREATE_OPTS = ["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES", "BIGTIFF=IF_SAFER"]


def _get(params, retries=5):
    """S3 listing with backoff. A transient connection drop once killed 91
    consecutive nights of sampling because there was no retry here."""
    delay, last = 2.0, None
    for i in range(retries):
        try:
            r = _session.get(BUCKET, params=params, timeout=90)
            r.raise_for_status()
            return r
        except Exception as e:
            last = e
            if i == retries - 1:
                break
            time.sleep(delay); delay = min(delay * 2, 30.0)
    raise RuntimeError(f"S3 list failed after {retries} attempts: {last}")


def _list(prefix, max_keys=1000):
    keys, token = [], None
    while True:
        p = {"list-type": "2", "prefix": prefix, "max-keys": str(max_keys)}
        if token:
            p["continuation-token"] = token
        r = _get(p)
        keys += re.findall(r"<Key>([^<]+)</Key>", r.text)
        m = re.search(r"<NextContinuationToken>([^<]+)</", r.text)
        if not m or "<IsTruncated>true</IsTruncated>" not in r.text:
            break
        token = m.group(1)
    return keys


def granules(date: str, product="SVDNB"):
    """All granules for a date ('YYYY-MM-DD'). Bucket uses npp_YYYYMM/ prefixes."""
    y, m, d = date.split("-")
    return _list(f"npp_{y}{m}/{product}_npp_d{y}{m}{d}")


def open_granule(key, retries=4):
    """gdal.Open with backoff -- /vsicurl/ raises on transient network errors."""
    delay, last = 2.0, None
    for i in range(retries):
        try:
            return gdal.Open("/vsicurl/" + BUCKET + key)
        except Exception as e:
            last = e
            if i == retries - 1:
                break
            time.sleep(delay); delay = min(delay * 2, 20.0)
    raise RuntimeError(f"open failed after {retries}: {last}")


def bounds(key):
    """(xmin, ymin, xmax, ymax) of a granule, from its header only."""
    ds = open_granule(key)
    gt = ds.GetGeoTransform()
    x0, y1 = gt[0], gt[3]
    x1 = x0 + gt[1] * ds.RasterXSize
    y0 = y1 + gt[5] * ds.RasterYSize
    ds = None
    return (x0, y0, x1, y1)


def utc_hhmm(key):
    t = re.search(r"_t(\d{7})", key)
    return f"{t.group(1)[:2]}:{t.group(1)[2:4]}" if t else "??:??"


def covering(bbox, date, time_window=None, product="SVDNB"):
    """Granules intersecting bbox on a date.

    time_window narrows the header probes: the night overpass over longitude L
    is near (01:30 local solar), i.e. UTC ~ 01:30 - L/15 hours. Probing every
    granule is ~2.5 s each, so this matters.
    """
    keys = granules(date, product)
    if time_window:
        lo, hi = time_window
        keys = [k for k in keys
                if lo <= int(re.search(r"_t(\d{2})", k).group(1)) <= hi]
    out = []
    for k in keys:
        try:
            b = bounds(k)
        except Exception:
            continue
        if not (b[2] < bbox[0] or b[0] > bbox[2] or b[3] < bbox[1] or b[1] > bbox[3]):
            out.append((k, b))
    return out


def overpass_utc_hours(lon):
    """Approximate UTC hour of the ~01:30 local-solar night overpass."""
    h = 1.5 - lon / 15.0
    return h % 24


def mosaic(keys, bbox, out_path, res=1/240.0, overwrite=False):
    """Mosaic granules onto a fixed grid clipped to bbox. Only the blocks that
    intersect bbox cross the network."""
    if os.path.exists(out_path) and not overwrite:
        return out_path
    srcs = ["/vsicurl/" + BUCKET + k for k in keys]
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    vrt = out_path + ".vrt"
    gdal.BuildVRT(vrt, srcs, outputBounds=bbox, xRes=res, yRes=res,
                  srcNodata=-999.3, VRTNodata=float("nan"))
    tmp = out_path + ".tmp.tif"
    gdal.Translate(tmp, vrt, creationOptions=CREATE_OPTS,
                   outputType=gdal.GDT_Float32, noData=float("nan"))
    os.remove(vrt); os.replace(tmp, out_path)
    return out_path
