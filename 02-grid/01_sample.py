"""Step 1 -- nightly radiance integrated over city footprints.

A full-country mosaic costs ~331 s; detecting a blackout does not need one.
Each city is a windowed read of a few hundred pixels straight from the remote
COG, so a night costs seconds instead of minutes.

All cities on a given night are read from THE SAME granule, so moonlight,
atmosphere and viewing geometry are shared and the target/control ratio is
meaningful.
"""
import sys, os, re, json, math, argparse, datetime as dt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
from osgeo import gdal
import viirs, paths
from cities import ALL, REGION

gdal.UseExceptions()
P = paths.project("02-grid")


def pick_orbit(date):
    """Best ORBIT for the night, not best single granule.

    Control cities sit at the geographic extremes (Accra -1.6E, Yaounde 11.5E)
    and one ~5-minute granule rarely reaches both them and Nigeria: at a single
    granule the controls appeared on only 44-67% of nights, which destroys the
    reference.

    Granules within ONE orbit are consecutive and ~90 s apart, so moonlight,
    atmosphere and geometry are effectively identical across them -- combining
    them is safe. What is NOT safe is mixing orbits ~100 minutes apart, which
    leaves a visible brightness seam. So: group by orbit id (b##### in the
    filename) and take the orbit that reaches the most cities.
    """
    cands = viirs.covering(REGION, date, time_window=(0, 3))
    if not cands:
        return None
    orbits = {}
    for key, b in cands:
        m = re.search(r"_b(\d+)_", key)
        if m:
            orbits.setdefault(m.group(1), []).append((key, b))

    def reach(granules):
        hit = set()
        for name, lon, lat, rkm, role in ALL:
            for key, b in granules:
                if b[0] <= lon <= b[2] and b[1] <= lat <= b[3]:
                    hit.add(name); break
        return hit

    best = max(orbits.items(), key=lambda kv: len(reach(kv[1])))
    orbit_id, granules = best
    return orbit_id, granules, reach(granules)


def sample(date, flare_ceiling=250.0):
    got = pick_orbit(date)
    if not got:
        return None
    orbit_id, granules, reachable = got

    # open each granule in the chosen orbit once
    opened = []
    for key, b in granules:
        try:
            ds = gdal.Open("/vsicurl/" + viirs.BUCKET + key)
            opened.append((key, b, ds, ds.GetGeoTransform(), ds.GetRasterBand(1)))
        except Exception:
            continue
    if not opened:
        return None

    rec = {"date": date, "orbit": orbit_id,
           "granules": [os.path.basename(k) for k, *_ in opened],
           "utc": viirs.utc_hhmm(opened[0][0]),
           "n_reachable": len(reachable), "cities": {}}

    for name, lon, lat, rkm, role in ALL:
        hit = next(((k, b, ds, gt, band) for k, b, ds, gt, band in opened
                    if b[0] <= lon <= b[2] and b[1] <= lat <= b[3]), None)
        if hit is None:
            continue
        key, b, ds, gt, band = hit
        nodata = band.GetNoDataValue()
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
            "role": role, "n_px": int(v.size), "granule_utc": viirs.utc_hhmm(key),
            "sum": round(float(np.nansum(vf)), 2),
            "mean": round(float(np.nanmean(vf)), 4),
            "p90": round(float(np.nanpercentile(vf, 90)), 3) if vf.size else None,
            "flare_px": int((v >= flare_ceiling).sum()),
        }
    for *_, ds, _g, _b in opened:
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
                        n = len(r["cities"])
                        print(f"  {s}  orbit b{r['orbit']}  {len(r['granules'])} granules  "
                              f"{n}/15 cities", flush=True)
                    else:
                        print(f"  {s}  no granule", flush=True)
                except Exception as e:
                    print(f"  {s}  ERROR {str(e)[:70]}", flush=True)
            d += dt.timedelta(days=1)
    print("done ->", a.out)
