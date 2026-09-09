"""Sentinel-1 RTC windowed access.

Never downloads a whole scene: GDAL warps straight from the signed remote COG
and only the blocks intersecting the AOI cross the network.
"""
from __future__ import annotations
import os, math
from osgeo import gdal, osr
import stac

gdal.UseExceptions()

CREATE_OPTS = ["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES",
               "BLOCKXSIZE=512", "BLOCKYSIZE=512", "BIGTIFF=IF_SAFER"]


def utm_crs_for(bbox):
    """Pick the UTM zone covering the AOI centroid (metric CRS for area/threshold work)."""
    lon = (bbox[0] + bbox[2]) / 2.0
    lat = (bbox[1] + bbox[3]) / 2.0
    zone = int(math.floor((lon + 180) / 6) % 60) + 1
    return f"EPSG:{(326 if lat >= 0 else 327)}{zone:02d}"


def bbox_to_crs(bbox, dst_crs):
    """Reproject a WGS84 bbox into dst_crs, returning (minx, miny, maxx, maxy)."""
    src = osr.SpatialReference(); src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst = osr.SpatialReference(); dst.SetFromUserInput(dst_crs)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, dst)
    xs, ys = [], []
    for x, y in ((bbox[0],bbox[1]),(bbox[0],bbox[3]),(bbox[2],bbox[1]),(bbox[2],bbox[3])):
        px, py, _ = tr.TransformPoint(x, y)
        xs.append(px); ys.append(py)
    return (min(xs), min(ys), max(xs), max(ys))


def snap(bounds, res):
    """Snap bounds outward to the resolution grid so every date aligns pixel-for-pixel."""
    minx, miny, maxx, maxy = bounds
    return (math.floor(minx/res)*res, math.floor(miny/res)*res,
            math.ceil(maxx/res)*res,  math.ceil(maxy/res)*res)


def fetch_window(item, asset, aoi_wgs84, out_path, res=10, dst_crs=None, overwrite=False):
    """Clip one STAC asset to the AOI and write a local COG. Returns out_path."""
    if os.path.exists(out_path) and not overwrite:
        return out_path
    dst_crs = dst_crs or utm_crs_for(aoi_wgs84)
    bounds  = snap(bbox_to_crs(aoi_wgs84, dst_crs), res)
    href    = stac.sign(item["assets"][asset]["href"])

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + ".tmp.tif"
    gdal.Warp(tmp, "/vsicurl/" + href,
              dstSRS=dst_crs, outputBounds=bounds, xRes=res, yRes=res,
              resampleAlg="bilinear", dstNodata=float("nan"),
              outputType=gdal.GDT_Float32,
              creationOptions=CREATE_OPTS, multithread=True,
              warpOptions=["NUM_THREADS=ALL_CPUS"])
    os.replace(tmp, out_path)
    return out_path


def to_db(path_in, path_out, floor=1e-5):
    """Linear gamma0 -> dB. Thresholding is done in dB where water/land is bimodal."""
    import numpy as np
    ds = gdal.Open(path_in)
    a  = ds.GetRasterBand(1).ReadAsArray().astype("float32")
    a[a <= 0] = np.nan
    db = 10.0 * np.log10(np.maximum(a, floor))
    drv = gdal.GetDriverByName("GTiff")
    out = drv.Create(path_out, ds.RasterXSize, ds.RasterYSize, 1,
                     gdal.GDT_Float32, options=CREATE_OPTS)
    out.SetGeoTransform(ds.GetGeoTransform()); out.SetProjection(ds.GetProjection())
    b = out.GetRasterBand(1); b.WriteArray(db); b.SetNoDataValue(float("nan"))
    out.FlushCache(); out = None
    return path_out
