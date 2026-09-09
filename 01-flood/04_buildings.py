"""Step 4 -- building exposure.

Google Open Buildings v3 (S2 level-4 tile 105 covers the confluence). We use the
POINT release: centroids are all that's needed to intersect a flood raster, and
they are a fraction of the polygon volume.

Confidence: Google publishes a per-tile threshold for a stated precision.
For tile 105 that is 0.737 at 90% precision -- so that is what we use, rather
than an invented cutoff. Building counts are reported at that precision level
and the threshold is stated in the output.
"""
import sys, os, csv, gzip, io, json, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
from osgeo import gdal, osr
import paths

gdal.UseExceptions()
P = paths.project("01-flood")
CACHE = P["cache"]

TILE = "105"
URL  = f"https://storage.googleapis.com/open-buildings-data/v3/points_s2_level_4_gzip/{TILE}_buildings.csv.gz"
AOI  = [6.55, 7.60, 7.05, 8.05]
CONF = 0.737          # Google's published threshold for 90% precision, tile 105


def download():
    dst = os.path.join(CACHE, f"{TILE}_buildings_points.csv.gz")
    if os.path.exists(dst) and os.path.getsize(dst) > 6e8:
        print(f"cached: {dst} ({os.path.getsize(dst)/1e6:.0f} MB)"); return dst
    print(f"downloading {URL}")
    tmp = dst + ".part"
    with urllib.request.urlopen(URL, timeout=120) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("content-length", 0)); got = 0; mark = 0
        while True:
            chunk = r.read(1 << 22)
            if not chunk: break
            f.write(chunk); got += len(chunk)
            if total and got - mark > 1e8:
                mark = got; print(f"   {got/1e6:6.0f} / {total/1e6:.0f} MB", flush=True)
    os.replace(tmp, dst)
    print(f"   done {os.path.getsize(dst)/1e6:.0f} MB")
    return dst


def filter_to_aoi(gz):
    """One streaming pass; keep only AOI points above the confidence threshold."""
    out = os.path.join(P["work"], "buildings_aoi.csv")
    if os.path.exists(out) and os.path.getsize(out) > 1000:
        n = sum(1 for _ in open(out)) - 1
        print(f"cached AOI buildings: {n:,}")
        return out, None, n
    n_all = n_aoi = n_keep = 0
    with gzip.open(gz, "rt") as fh, open(out, "w", newline="") as w:
        rd = csv.reader(fh); hdr = next(rd)
        wr = csv.writer(w); wr.writerow(["lat", "lon", "area_m2", "confidence"])
        for row in rd:
            n_all += 1
            lat = float(row[0]); lon = float(row[1])
            if not (AOI[1] <= lat <= AOI[3] and AOI[0] <= lon <= AOI[2]):
                continue
            n_aoi += 1
            conf = float(row[3])
            if conf < CONF: continue
            n_keep += 1
            wr.writerow([row[0], row[1], row[2], row[3]])
    print(f"scanned {n_all:,} buildings in tile {TILE}")
    print(f"  in AOI            : {n_aoi:,}")
    print(f"  conf >= {CONF}     : {n_keep:,}  (90% precision)")
    return out, n_aoi, n_keep


def sample_masks(csv_path):
    """Sample each flood mask at building centroids (nearest-neighbour, exact grid)."""
    import glob
    lat, lon, area = [], [], []
    with open(csv_path) as fh:
        for r in csv.DictReader(fh):
            lat.append(float(r["lat"])); lon.append(float(r["lon"])); area.append(float(r["area_m2"]))
    lat = np.array(lat); lon = np.array(lon); area = np.array(area)

    masks = sorted(glob.glob(os.path.join(P["work"], "flood_*.tif")))
    ref = gdal.Open(masks[0]); gt = ref.GetGeoTransform()
    src = osr.SpatialReference(); src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst = osr.SpatialReference(); dst.ImportFromWkt(ref.GetProjection())
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, dst)
    pts = np.array(tr.TransformPoints(list(zip(lon, lat))))
    col = ((pts[:, 0] - gt[0]) / gt[1]).astype(int)
    row = ((pts[:, 1] - gt[3]) / gt[5]).astype(int)
    ok = (col >= 0) & (col < ref.RasterXSize) & (row >= 0) & (row < ref.RasterYSize)

    from scipy import ndimage
    results = {}
    for m in masks:
        date = os.path.basename(m)[6:16]
        ds2 = gdal.Open(m); arr = ds2.GetRasterBand(1).ReadAsArray(); ds2 = None
        fl = arr == 1
        # metres from each building centroid to the nearest detected flood pixel
        dist = ndimage.distance_transform_edt(~fl, sampling=abs(gt[1]))
        d = np.full(len(lat), np.inf); d[ok] = dist[row[ok], col[ok]]
        bands = {f"within_{r}m": int((d <= r).sum()) for r in (0, 100, 250, 500)}
        bands["within_0m"] = int((d == 0).sum())
        results[date] = {**bands,
                         "pct_within_500m": round(100 * (d <= 500).sum() / len(lat), 2)}
        print(f"  {date}:  in flood {(d==0).sum():>6,} | <=100m {(d<=100).sum():>6,} "
              f"| <=250m {(d<=250).sum():>6,} | <=500m {(d<=500).sum():>7,}")
    return results, len(lat)


if __name__ == "__main__":
    gz = download()
    csv_path, n_aoi, n_keep = filter_to_aoi(gz)
    print("\nintersecting with flood masks:")
    res, total = sample_masks(csv_path)
    out = {"tile": TILE, "confidence_threshold": CONF,
           "precision": "90%", "buildings_in_aoi": total,
           "source": "Google Open Buildings v3 (points)",
           "metric": "distance from building centroid to nearest detected flood pixel",
           "caveat": ("SAR low-backscatter flood mapping is structurally blind to "
                      "flooding INSIDE settlements: walls produce double-bounce and "
                      "built-up areas measure ~3.7 dB BRIGHTER than surroundings here "
                      "(-5.4 vs -9.1 dB baseline). The in-flood count is therefore a "
                      "lower bound that should not be read as an exposure figure; the "
                      "proximity bands are the defensible metric."),
           "dates": res}
    with open(os.path.join(P["out"], "building_exposure.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nwrote {P['out']}/building_exposure.json")
