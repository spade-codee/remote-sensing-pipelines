"""Step 5 -- flooded vegetation, and the corrected total flood extent.

Open water (step 2) is a backscatter DROP. Flooded vegetation is a RISE, from
trunk-water double bounce. Adding it converts the step-2 extent from a lower
bound into a defensible total.

Built-up areas are masked explicitly: walls double-bounce exactly like flooded
trunks, so a rise-based detector cannot tell a flooded street from flooded
forest. We exclude settlements rather than silently mislabel them.
"""
import sys, os, glob, csv, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
from osgeo import gdal, osr
from scipy import ndimage
import paths, vegflood as VF

gdal.UseExceptions()
P = paths.project("01-flood"); AUX = os.path.join(P["work"], "aux")
PIX = 20 * 20 / 1e6


def rd(p):
    d = gdal.Open(p); a = d.GetRasterBand(1).ReadAsArray().astype("float32"); d = None; return a

def db(a):
    a = np.where(a > 0, a, np.nan); return 10 * np.log10(a)

def stack_median(paths_):
    return np.nanmedian(np.stack([db(rd(f)) for f in paths_]), axis=0)

def write_like(path, arr, ref_path, dtype=gdal.GDT_Byte):
    ref = gdal.Open(ref_path)
    out = gdal.GetDriverByName("GTiff").Create(
        path, ref.RasterXSize, ref.RasterYSize, 1, dtype,
        options=["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES"])
    out.SetGeoTransform(ref.GetGeoTransform()); out.SetProjection(ref.GetProjection())
    out.GetRasterBand(1).WriteArray(arr); out.FlushCache(); out = None


def main(season=True):
    """season=True uses the phenology-matched Sep-Oct baseline (2021, 2023).

    A dry-season baseline is wrong for RISE detection: high ground alone rose
    +2.13 dB between Nov-Mar and October purely from wet-season biomass, which
    swamps the ~3-6 dB double-bounce signal we are trying to find.
    """
    sub = "season" if season else "dry"
    base_vv = sorted(glob.glob(os.path.join(P["work"], sub, "*_vv.tif")))
    base_vh = sorted(glob.glob(os.path.join(P["work"], sub, "*_vh.tif")))
    if len(base_vh) < 3:
        print(f"need the {sub} VH stack (have {len(base_vh)})"); return
    print(f"baseline = {sub.upper()} ({len(base_vv)} VV + {len(base_vh)} VH scenes)")
    if season:
        print("  dates:", ", ".join(os.path.basename(f)[:10] for f in base_vv))
    vv_base = stack_median(base_vv)
    vh_base = stack_median(base_vh)
    print(f"  VV baseline med {np.nanmedian(vv_base):.1f} dB | VH baseline med {np.nanmedian(vh_base):.1f} dB")

    # terrain plausibility (same HAND approximation as step 2)
    gsw = np.nan_to_num(rd(os.path.join(AUX, "gsw_occurrence.tif")), nan=0)
    dem = rd(os.path.join(AUX, "dem.tif"))
    perm = gsw > 50
    _, idx = ndimage.distance_transform_edt(~perm, return_indices=True)
    hand = dem - dem[idx[0], idx[1]]
    terrain_ok = hand <= 15.0

    # built-up mask from the SAME footprints used for exposure
    ref = os.path.join(P["work"], "flood_2022-10-13.tif")
    ds = gdal.Open(ref); gt = ds.GetGeoTransform()
    src = osr.SpatialReference(); src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst = osr.SpatialReference(); dst.ImportFromWkt(ds.GetProjection())
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    lat, lon = [], []
    for r in csv.DictReader(open(os.path.join(P["work"], "buildings_aoi.csv"))):
        lat.append(float(r["lat"])); lon.append(float(r["lon"]))
    pts = np.array(osr.CoordinateTransformation(src, dst)
                   .TransformPoints(list(zip(lon, lat))))
    bc = ((pts[:, 0] - gt[0]) / gt[1]).astype(int)
    br = ((pts[:, 1] - gt[3]) / gt[5]).astype(int)
    inb = (bc >= 0) & (bc < ds.RasterXSize) & (br >= 0) & (br < ds.RasterYSize)
    built = VF.built_up_mask(br[inb], bc[inb], vv_base.shape)
    print(f"  built-up mask: {built.sum()*PIX:.1f} km² excluded (double-bounce confusion)")

    results = {}
    for m in sorted(glob.glob(os.path.join(P["work"], "flood_2022-*.tif"))):
        date = os.path.basename(m)[6:16]
        vvf = os.path.join(P["work"], "flood", f"{date}_vv.tif")
        vhf = os.path.join(P["work"], "flood", f"{date}_vh.tif")
        if not (os.path.exists(vvf) and os.path.exists(vhf)):
            print(f"  {date}: missing VV/VH pair, skipping"); continue

        open_water = rd(m) == 1
        r = VF.detect(db(rd(vvf)), vv_base, db(rd(vhf)), vh_base,
                      open_water, built, terrain_ok, k=2.5)
        if r is None:
            print(f"  {date}: null distribution too small"); continue

        veg = VF.despeckle(r["mask"]) if hasattr(VF, "despeckle") else r["mask"]
        from flood import despeckle
        veg = despeckle(r["mask"], min_pixels=12)

        ow, fv = open_water.sum()*PIX, veg.sum()*PIX
        print(f"\n{date}:  ΔVV threshold +{r['threshold_db']:.2f} dB "
              f"(null µ={r['null_mu']:+.2f} σ={r['null_sigma']:.2f} dB, k=2.5)")
        print(f"   open water          {ow:8.1f} km²")
        print(f"   flooded vegetation  {fv:8.1f} km²")
        print(f"   TOTAL FLOOD         {ow+fv:8.1f} km²   (+{100*fv/ow:.0f}% over open water alone)")

        write_like(os.path.join(P["work"], f"vegflood_{date}.tif"), veg.astype("uint8"), m)
        write_like(os.path.join(P["work"], f"totalflood_{date}.tif"),
                   (open_water | veg).astype("uint8"), m)
        results[date] = {"open_water_km2": round(ow,1), "flooded_vegetation_km2": round(fv,1),
                         "total_flood_km2": round(ow+fv,1),
                         "delta_vv_threshold_db": round(float(r["threshold_db"]),2),
                         "null_mu_db": round(float(r["null_mu"]),3),
                         "null_sigma_db": round(float(r["null_sigma"]),3)}

    with open(os.path.join(P["out"], "vegflood_stats.json"), "w") as fh:
        json.dump({"baseline": sub,
                   "method": ("VV double-bounce rise vs phenology-matched Sep-Oct "
                              "median of non-flood years (2021, 2023); threshold = "
                              "null(median + 2.5·MADσ) over high ground; built-up "
                              "excluded because walls double-bounce identically"),
                   "dates": results}, fh, indent=2)
    print(f"\nwrote {P['out']}/vegflood_stats.json")


if __name__ == "__main__":
    main(season="--dry" not in sys.argv)
