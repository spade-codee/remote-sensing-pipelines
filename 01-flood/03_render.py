"""Step 3 -- render compositing passes for the flood sequence.

Passes are rendered separately with alpha so each can be graded, glowed and
time-offset independently in Fusion. Nothing here is baked together.
"""
import sys, os, glob, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import paths, render
render.init()

from qgis.core import (QgsRasterLayer, QgsHillshadeRenderer,
                       QgsSingleBandPseudoColorRenderer, QgsColorRampShader,
                       QgsRasterShader, QgsPalettedRasterRenderer)
from qgis.PyQt.QtGui import QColor

P   = paths.project("01-flood")
AUX = os.path.join(P["work"], "aux")

# delivery 4K; plate rendered 1.5x so 2D camera moves happen in post, no re-render
DELIVERY = (3840, 2160)
PLATE    = (int(DELIVERY[0] * 1.5), int(DELIVERY[1] * 1.5))


def terrain_layer():
    l = QgsRasterLayer(os.path.join(AUX, "dem.tif"), "terrain")
    r = QgsHillshadeRenderer(l.dataProvider(), 1, 315.0, 40.0)
    r.setZFactor(6.0)                      # 20 m pixels need exaggeration to read
    l.setRenderer(r)
    render.darken(l, brightness=-20, contrast=0)    # gentle; opacity does the rest
    l.setOpacity(0.62)
    return l


def ramp_layer(path, name, stops):
    l = QgsRasterLayer(path, name)
    sh = QgsRasterShader(); ramp = QgsColorRampShader()
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(*c), str(v))
                               for v, c in stops])
    sh.setRasterShaderFunction(ramp)
    l.setRenderer(QgsSingleBandPseudoColorRenderer(l.dataProvider(), 1, sh))
    return l


def mask_layer(path, name, rgba):
    """0/1 mask -> transparent / solid colour."""
    l = QgsRasterLayer(path, name)
    classes = [QgsPalettedRasterRenderer.Class(0, QColor(0, 0, 0, 0), "dry"),
               QgsPalettedRasterRenderer.Class(1, QColor(*rgba), "flood")]
    l.setRenderer(QgsPalettedRasterRenderer(l.dataProvider(), 1, classes))
    return l


def main():
    masks = sorted(glob.glob(os.path.join(P["work"], "flood_*.tif")))
    if not masks:
        print("no flood masks -- run 02_detect.py first"); return

    terrain = terrain_layer()
    permanent = ramp_layer(os.path.join(AUX, "gsw_occurrence.tif"), "permanent",
                           [(0, (0,0,0,0)), (50, (0,0,0,0)),
                            (51, (38,110,160,235)), (100, (20,80,130,255))])

    # frame on the confluence, cropping to 16:9 rather than padding with void
    from osgeo import osr
    src = osr.SpatialReference(); src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst = osr.SpatialReference(); dst.ImportFromEPSG(32632)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    cx, cy, _ = osr.CoordinateTransformation(src, dst).TransformPoint(6.76, 7.83)

    e = terrain.extent()
    extent = render.aspect_extent(
        (e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum()),
        PLATE, mode="crop", centre=(cx, cy))
    print(f"plate {PLATE[0]}x{PLATE[1]} (delivery {DELIVERY[0]}x{DELIVERY[1]}, 1.5x headroom)")
    print(f"framed on confluence: {(extent[2]-extent[0])/1000:.0f} x {(extent[3]-extent[1])/1000:.0f} km")

    for i, m in enumerate(masks):
        date = os.path.basename(m)[6:16]
        flood = mask_layer(m, f"flood_{date}", (255, 92, 46, 245))   # hot amber-red
        out = render.render_passes(
            {"terrain": [terrain], "permanent": [permanent], "flood": [flood]},
            extent, PLATE, P["frames"], frame=i, crs="EPSG:32632")
        sizes = {k: f"{os.path.getsize(v)/1e6:.1f}MB" for k, v in out.items()}
        print(f"  frame {i:03d}  {date}  {sizes}")

    with open(os.path.join(P["out"], "render_manifest.json"), "w") as fh:
        json.dump({"plate": PLATE, "delivery": DELIVERY, "crs": "EPSG:32632",
                   "extent": extent, "frames": len(masks),
                   "passes": ["terrain", "permanent", "flood"],
                   "dates": [os.path.basename(m)[6:16] for m in masks]}, fh, indent=2)
    print(f"\nframes -> {P['frames']}")


if __name__ == "__main__":
    main()
