"""Step 1 -- nightly radiance integrated over city footprints.

A full-country mosaic costs ~331 s; detecting a blackout does not need one.
Each city is a windowed read of a few hundred pixels straight from the remote
COG, so a night costs seconds instead of minutes.

All cities on a given night are read from THE SAME granule, so moonlight,
atmosphere and viewing geometry are shared and the target/control ratio is
meaningful.
"""
import sys, os, json, math, argparse, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
from osgeo import gdal
import viirs, paths
from cities import ALL, REGION

gdal.UseExceptions()
P = paths.project("02-grid")


def pick_granule(date):
    """The single granule with the largest overlap of the study region."""
    cands = viirs.covering(REGION, date, time_window=(0, 3))
    if not cands:
        return None
    def overlap(b):
        return (max(0, min(b[2], REGION[2]) - max(b[0], REGION[0])) *
                max(0, min(b[3], REGION[3]) - max(b[1], REGION[1])))
    cands.sort(key=lambda kb: overlap(kb[1]), reverse=True)
    key, b = cands[0]
    covered = overlap(b) / ((REGION[2]-REGION[0]) * (REGION[3]-REGION[1]))
    return key, b, covered


def sample(date, flare_ceiling=250.0):
    got = pick_granule(date)
    if not got:
        return None
    key, b, covered = got
    ds = gdal.Open("/vsicurl/" + viirs.BUCKET + key)
    gt = ds.GetGeoTransform()
    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()

    rec = {"date": date, "granule": os.path.basename(key),
           "utc": viirs.utc_hhmm(key), "region_covered": round(covered, 3),
           "cities": {}}

    for name, lon, lat, rkm, role in ALL:
        dlat = rkm / 111.0
        dlon = rkm / (111.0 * math.cos(math.radians(lat)))
        x0 = int((lon - dlon - gt[0]) / gt[1]); x1 = int((lon + dlon - gt[0]) / gt[1])
        y0 = int((lat + dlat - gt[3]) / gt[5]); y1 = int((lat - dlat - gt[3]) / gt[5])
        x0, x1 = max(0, min(x0, x1)), min(ds.RasterXSize, max(x0, x1))
        y0, y1 = max(0, min(y0, y1)), min(ds.RasterYSize, max(y0, y1))
        if x1 <= x0 or y1 <= y0:
            continue
        a = band.ReadAsArray(x0, y0, x1-x0, y1-y0)
        if a is None:
            continue
        a = a.astype("float32")
        if nodata is not None:
            a[a == nodata] = np.nan
        a[a < 0] = np.nan
        v = a[np.isfinite(a)]
        if v.size == 0:
            continue
        # gas flares burn independently of the grid -- exclude them or a
        # blackout is invisible at flare-adjacent sites
        vf = v[v < flare_ceiling]
        rec["cities"][name] = {
            "role": role, "n_px": int(v.size),
            "sum": round(float(np.nansum(vf)), 2),
            "mean": round(float(np.nanmean(vf)), 4),
            "p90": round(float(np.nanpercentile(vf, 90)), 3) if vf.size else None,
            "flare_px": int((v >= flare_ceiling).sum()),
        }
    ds = None
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--out", default=os.path.join(P["work"], "city_series.jsonl"))
    a = ap.parse_args()

    d0 = dt.date.fromisoformat(a.start); d1 = dt.date.fromisoformat(a.end)
    done = set()
    if os.path.exists(a.out):
        done = {json.loads(l)["date"] for l in open(a.out) if l.strip()}
        print(f"resuming: {len(done)} nights already sampled")

    with open(a.out, "a") as fh:
        d = d0
        while d <= d1:
            s = d.isoformat()
            if s not in done:
                try:
                    r = sample(s)
                    if r:
                        fh.write(json.dumps(r) + "\n"); fh.flush()
                        n = len(r["cities"]); lag = r["cities"].get("Lagos", {})
                        print(f"  {s}  t{r['utc']}  cov={r['region_covered']:.2f}  "
                              f"{n} cities  Lagos sum={lag.get('sum','-')}", flush=True)
                    else:
                        print(f"  {s}  no granule", flush=True)
                except Exception as e:
                    print(f"  {s}  ERROR {str(e)[:70]}", flush=True)
            d += dt.timedelta(days=1)
    print("done ->", a.out)
