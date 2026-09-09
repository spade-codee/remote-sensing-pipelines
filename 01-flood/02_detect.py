"""Step 2 -- flood extent from the Sentinel-1 RTC stack.

Chain:
  1. dry-season baseline  = per-pixel temporal MEDIAN of dry dB (speckle-robust)
  2. threshold            = tile-based Otsu on the flood image (self-calibrating)
  3. water                = dark now AND >=3 dB darker than baseline
  4. minus permanent water (JRC GSW)  -> flood, not river
  5. minus implausible terrain (HAND) -> kills radar shadow on hillsides
  6. minus speckle (connected components)
"""
import sys, os, glob, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
from osgeo import gdal
import paths, flood as F

gdal.UseExceptions()
P = paths.project("01-flood")
AUX = os.path.join(P["work"], "aux")
PIX_KM2 = 20 * 20 / 1e6          # one 20 m pixel in km^2


def read(path):
    ds = gdal.Open(path)
    return ds.GetRasterBand(1).ReadAsArray().astype("float32"), ds


def to_db(lin):
    lin = np.where(lin > 0, lin, np.nan)
    return 10.0 * np.log10(lin)


def write_like(path, arr, ref_ds, dtype=gdal.GDT_Byte, nodata=None):
    drv = gdal.GetDriverByName("GTiff")
    out = drv.Create(path, ref_ds.RasterXSize, ref_ds.RasterYSize, 1, dtype,
                     options=["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES"])
    out.SetGeoTransform(ref_ds.GetGeoTransform())
    out.SetProjection(ref_ds.GetProjection())
    b = out.GetRasterBand(1); b.WriteArray(arr)
    if nodata is not None: b.SetNoDataValue(nodata)
    out.FlushCache(); out = None
    return path


def hand_lite(dem, water_mask, max_m=15.0):
    """Height above nearest drainage, approximated.

    True HAND needs flow routing. Here the permanent-water network IS the
    drainage, so for each pixel we take the elevation of the nearest permanent
    water cell (exact Euclidean, via distance transform) and subtract. Flat
    floodplain -> small values; hillsides -> large. Good enough to kill radar
    shadow, and honest about what it is.
    """
    from scipy import ndimage
    if water_mask.sum() == 0:
        return np.zeros_like(dem, bool), None
    _, idx = ndimage.distance_transform_edt(~water_mask, return_indices=True)
    drain_elev = dem[idx[0], idx[1]]
    hand = dem - drain_elev
    return (hand <= max_m), hand


def main():
    dry_files = sorted(glob.glob(os.path.join(P["work"], "dry", "*_vv.tif")))
    fl_files  = sorted(glob.glob(os.path.join(P["work"], "flood", "*_vv.tif")))
    if not dry_files or not fl_files:
        print(f"need both stacks (dry={len(dry_files)} flood={len(fl_files)})"); return

    print(f"dry baseline from {len(dry_files)} scenes:")
    for f in dry_files: print("   ", os.path.basename(f))
    stack = np.stack([to_db(read(f)[0]) for f in dry_files])
    baseline = np.nanmedian(stack, axis=0)
    del stack
    _, ref = read(dry_files[0])
    write_like(os.path.join(P["work"], "baseline_vv_db.tif"), baseline, ref,
               gdal.GDT_Float32, float("nan"))
    print(f"  baseline dB: p5={np.nanpercentile(baseline,5):.1f} "
          f"med={np.nanmedian(baseline):.1f} p95={np.nanpercentile(baseline,95):.1f}")

    gsw, _ = read(os.path.join(AUX, "gsw_occurrence.tif"))
    dem, _ = read(os.path.join(AUX, "dem.tif"))
    permanent = np.nan_to_num(gsw, nan=0) > 50
    terrain_ok, hand = hand_lite(dem, permanent, max_m=15.0)
    print(f"  permanent water: {permanent.sum()*PIX_KM2:.1f} km^2")
    print(f"  terrain-plausible (HAND<=15m): {terrain_ok.mean()*100:.0f}% of AOI")

    results = {}
    for f in fl_files:
        date = os.path.basename(f)[:10]
        fdb, ds = read(f); fdb = to_db(fdb)
        thr, ntiles, _ = F.tiled_otsu(fdb, tile=256, min_sep=1.8)
        if not np.isfinite(thr):
            print(f"\n{date}: no bimodal tiles -- skipping"); continue

        raw   = F.detect(fdb, baseline, thr, drop_db=3.0)
        noperm = raw & ~permanent
        terr   = noperm & terrain_ok
        clean  = F.despeckle(terr, min_pixels=12)

        km2 = lambda m: m.sum() * PIX_KM2
        print(f"\n{date}:  Otsu threshold {thr:.1f} dB  (from {ntiles} bimodal tiles)")
        print(f"   raw dark+drop        {km2(raw):8.1f} km^2")
        print(f"   - permanent water    {km2(noperm):8.1f} km^2   (-{km2(raw)-km2(noperm):.1f})")
        print(f"   - implausible terrain{km2(terr):8.1f} km^2   (-{km2(noperm)-km2(terr):.1f})")
        print(f"   - speckle            {km2(clean):8.1f} km^2   (-{km2(terr)-km2(clean):.1f})  <- FLOOD")

        write_like(os.path.join(P["work"], f"flood_{date}.tif"), clean.astype("uint8"), ds)
        results[date] = {"threshold_db": round(thr,2), "bimodal_tiles": ntiles,
                         "flood_km2": round(km2(clean),1),
                         "permanent_water_km2": round(km2(permanent),1)}

    with open(os.path.join(P["out"], "flood_stats.json"), "w") as fh:
        json.dump(results, fh, indent=2)
    print(f"\nwrote {P['out']}/flood_stats.json")


if __name__ == "__main__":
    main()
