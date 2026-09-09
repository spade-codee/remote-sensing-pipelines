"""Step 1b -- auxiliary layers: permanent water and terrain.

JRC Global Surface Water (Pekel et al.) 'occurrence' = % of observations
1984-2021 in which a pixel was water. It is how we separate FLOOD from RIVER:
the Niger and Benue are water in every image, and calling them flood would be
the single most embarrassing error this map could make.

Copernicus DEM GLO-30 gives the terrain for the height-above-drainage filter.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import stac, s1, paths

AOI = [6.55, 7.60, 7.05, 8.05]
RES = 20
P = paths.project("01-flood")

def fetch(collection, asset, out_name, res=RES, resample="bilinear"):
    items = stac.search(stac.PLANETARY, [collection], bbox=AOI)
    if not items:
        print(f"  {collection}: NO ITEMS"); return None
    print(f"  {collection}: {len(items)} item(s) -> using {items[0]['id']}")
    dst = os.path.join(P["work"], "aux", out_name)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if len(items) == 1:
        s1.fetch_window(items[0], asset, AOI, dst, res=res)
    else:
        # mosaic several tiles through a VRT, then clip once
        from osgeo import gdal
        hrefs = ["/vsicurl/" + stac.sign(i["assets"][asset]["href"]) for i in items]
        vrt = dst + ".vrt"
        gdal.BuildVRT(vrt, hrefs)
        crs = s1.utm_crs_for(AOI)
        bounds = s1.snap(s1.bbox_to_crs(AOI, crs), res)
        gdal.Warp(dst, vrt, dstSRS=crs, outputBounds=bounds, xRes=res, yRes=res,
                  resampleAlg=resample, creationOptions=s1.CREATE_OPTS)
        os.remove(vrt)
    print(f"     -> {out_name}  {os.path.getsize(dst)/1e6:.1f} MB")
    return dst

if __name__ == "__main__":
    print("permanent water (JRC GSW occurrence):")
    fetch("jrc-gsw", "occurrence", "gsw_occurrence.tif")
    print("terrain (Copernicus DEM GLO-30):")
    fetch("cop-dem-glo-30", "data", "dem.tif")
    print("done")
