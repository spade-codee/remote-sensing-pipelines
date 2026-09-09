"""Headless PyQGIS renderer that outputs COMPOSITING PASSES, not flat maps.

Why passes: a flat map render locks basemap, data, and labels into one image,
so any colour change means re-rendering the whole sequence. Rendering each
layer group separately with an alpha channel lets you grade, glow, blur and
time-offset them independently in Fusion/Resolve -- standard practice in motion
work, essentially unheard of in cartography.

Camera moves: do NOT script the extent per frame. Render an oversized plate
(1.5-2x delivery) with a FIXED extent and do pushes/pans as 2D moves inside it
in post. Free camera, no re-render, and no resampling artefacts.
"""
from __future__ import annotations
import os, atexit

from qgis.core import (QgsApplication, QgsMapSettings, QgsMapRendererParallelJob,
                       QgsRectangle, QgsCoordinateReferenceSystem)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor

_APP = None


def init():
    """Start a headless QGIS. Requires QT_QPA_PLATFORM=offscreen (set in env.sh)."""
    global _APP
    if _APP is None:
        QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH",
                                     "/Applications/QGIS.app/Contents/MacOS"), True)
        _APP = QgsApplication([], False)
        _APP.initQgis()
        atexit.register(lambda: _APP.exitQgis())
    return _APP


def render(layers, extent, size, out_png, crs=None, dpi=96,
           background=(0, 0, 0, 0)):
    """Render `layers` (top-first, as QGIS orders them) to a PNG with alpha.

    extent : (xmin, ymin, xmax, ymax) in CRS units -- fixed across the sequence
    size   : (width, height) in pixels -- the oversized plate
    """
    init()
    ms = QgsMapSettings()
    ms.setLayers(layers)
    ms.setExtent(QgsRectangle(*extent))
    ms.setOutputSize(QSize(*size))
    ms.setOutputDpi(dpi)
    ms.setBackgroundColor(QColor(*background))
    ms.setFlag(QgsMapSettings.Antialiasing, True)
    ms.setFlag(QgsMapSettings.UseAdvancedEffects, True)
    ms.setFlag(QgsMapSettings.DrawLabeling, True)
    if crs:
        ms.setDestinationCrs(QgsCoordinateReferenceSystem(crs))

    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    img = job.renderedImage()
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    if not img.save(out_png, "PNG"):
        raise RuntimeError(f"failed to save {out_png}")
    return out_png


def render_passes(passes: dict, extent, size, out_dir, frame=0, **kw):
    """Render each named pass to its own numbered PNG sequence.

    passes = {"basemap": [lyr...], "flood": [lyr...], "labels": [lyr...]}
    -> out_dir/basemap/basemap_00000.png, out_dir/flood/flood_00000.png, ...

    Each sequence imports into Resolve/Fusion as an image sequence on its own
    node, with alpha intact.
    """
    written = {}
    for name, layers in passes.items():
        if not layers:
            continue
        d = os.path.join(out_dir, name)
        p = os.path.join(d, f"{name}_{frame:05d}.png")
        written[name] = render(layers, extent, size, p, **kw)
    return written


def aspect_extent(extent, size, mode="pad", centre=None):
    """Match an extent to the output aspect ratio exactly.

    Without this QGIS letterboxes internally and your plate no longer maps 1:1
    to the geography -- which breaks any 2D camera move you do in post.

    mode="pad"  : grow the short axis (keeps all data, adds empty margin)
    mode="crop" : shrink the long axis (fills the frame, loses edges)
    centre      : (x, y) to frame on; defaults to the extent centre
    """
    xmin, ymin, xmax, ymax = extent
    w, h = xmax - xmin, ymax - ymin
    target = size[0] / size[1]
    cx, cy = centre if centre else ((xmin + xmax) / 2.0, (ymin + ymax) / 2.0)
    if mode == "crop":
        if w / h > target: w = h * target
        else:              h = w / target
    else:
        if w / h < target: w = h * target
        else:              h = w / target
    # slide the window back inside the source extent so we never frame on void
    if mode == "crop":
        if w <= (xmax - xmin):
            cx = min(max(cx, xmin + w/2), xmax - w/2)
        if h <= (ymax - ymin):
            cy = min(max(cy, ymin + h/2), ymax - h/2)
    return (cx - w/2, cy - h/2, cx + w/2, cy + h/2)


def darken(layer, brightness=-25, contrast=0, gamma=1.0):
    """Push a raster darker/punchier in the render pipe.

    A default QGIS hillshade renders near-white, which leaves no tonal room for
    a data layer to sit on top. Motion work wants the base plate DARK so the
    data reads as emissive against it.

    Go gently: a hillshade is already near the top of its range, so heavy
    contrast clips to crunchy blacks and blown highlights. Prefer a modest
    brightness cut plus layer opacity over a dark ground -- that is how you
    would build it in comp anyway, and it keeps the tonal gradient intact.
    """
    from qgis.core import QgsBrightnessContrastFilter
    f = QgsBrightnessContrastFilter()
    f.setBrightness(brightness); f.setContrast(contrast)
    try: f.setGamma(gamma)
    except AttributeError: pass
    layer.pipe().set(f)
    return layer
