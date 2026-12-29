"""SAR flood detection.

Threshold choice is the part that separates a real product from a tutorial.
A hardcoded "-15 dB" fails the moment you change scene, season or sensor, so
the threshold here is derived from the image itself using tile-based Otsu
(after Martinis et al.): split the scene into tiles, keep only tiles whose
histogram is genuinely bimodal (i.e. actually contain a water/land edge),
run Otsu on each, and take the median. Tiles that are all-land or all-water
have no edge to find and would poison a global Otsu -- so they are excluded.
"""
from __future__ import annotations
import numpy as np


def otsu(v: np.ndarray, bins: int = 256):
    """Otsu threshold + between-class variance (the separability score)."""
    v = v[np.isfinite(v)]
    if v.size < 64:
        return np.nan, 0.0
    hist, edges = np.histogram(v, bins=bins)
    centres = (edges[:-1] + edges[1:]) / 2.0
    w = hist.astype("float64") / hist.sum()
    omega = np.cumsum(w)
    mu = np.cumsum(w * centres)
    mu_t = mu[-1]
    denom = omega * (1.0 - omega)
    with np.errstate(divide="ignore", invalid="ignore"):
        sigma_b = (mu_t * omega - mu) ** 2 / denom
    sigma_b[~np.isfinite(sigma_b)] = 0.0
    k = int(np.argmax(sigma_b))
    return float(centres[k]), float(sigma_b[k])


def bimodality(v: np.ndarray) -> float:
    """Ashman's D-like separability: how far apart the two Otsu classes sit,
    in pooled standard deviations. > ~2 means a genuine two-population tile."""
    v = v[np.isfinite(v)]
    if v.size < 256:
        return 0.0
    t, _ = otsu(v)
    lo, hi = v[v <= t], v[v > t]
    if lo.size < 32 or hi.size < 32:
        return 0.0
    sd = np.sqrt((lo.var() + hi.var()) / 2.0)
    return 0.0 if sd == 0 else float(abs(hi.mean() - lo.mean()) / sd)


def tiled_otsu(db: np.ndarray, tile: int = 256, min_sep: float = 1.5,
               min_valid: float = 0.6, max_tiles: int = 400,
               water_ceiling: float = -13.0, dark_frac=(0.03, 0.70),
               plausible=(-25.0, -10.0)):
    """Median Otsu threshold over tiles that straddle a genuine WATER/land edge.

    The naive version -- "keep any bimodal tile" -- fails badly over land-heavy
    scenes: forest/bare-soil boundaries are strongly bimodal too, and they drag
    the threshold up to ~-7 dB, which is physically absurd for water. So a tile
    only qualifies if it ALSO contains a real dark population:

      * between 3% and 70% of its pixels below `water_ceiling` dB
        (below 3% = no water; above 70% = all water, no edge to find)
      * still bimodal by Ashman's D
      * and the resulting threshold lands in the physically plausible range
        for open water in VV gamma0

    Returns (threshold, n_tiles_used, per-tile thresholds).
    """
    h, w = db.shape
    cand = []
    for y in range(0, h - tile + 1, tile):
        for x in range(0, w - tile + 1, tile):
            sub = db[y:y+tile, x:x+tile]
            finite = np.isfinite(sub)
            if finite.mean() < min_valid:
                continue
            v = sub[finite]
            dark = float((v < water_ceiling).mean())
            if not (dark_frac[0] <= dark <= dark_frac[1]):
                continue                              # no water/land edge here
            if bimodality(v) < min_sep:
                continue
            t, _ = otsu(v)
            if np.isfinite(t) and plausible[0] <= t <= plausible[1]:
                cand.append(t)
    if not cand:
        return np.nan, 0, []
    if len(cand) > max_tiles:
        # Sample evenly. Tiles are in row order, so taking the first max_tiles
        # would calibrate on the north of the scene only.
        idx = np.linspace(0, len(cand) - 1, max_tiles).round().astype(int)
        cand = [cand[i] for i in idx]
    keep = cand
    return float(np.median(keep)), len(keep), keep


def hand_lite(dem, water_mask, max_m=15.0):
    """Height above nearest drainage, approximated.

    True HAND needs flow routing. Here the permanent-water network IS the
    drainage, so for each pixel we take the elevation of the nearest permanent
    water cell (exact Euclidean, via distance transform) and subtract. Flat
    floodplain -> small values; hillsides -> large. Good enough to kill radar
    shadow, and honest about what it is.

    Raises if there is no permanent water. An all-False mask here would delete
    every detection downstream and report 0 km^2 as if it were a finding.
    """
    from scipy import ndimage
    if not water_mask.any():
        raise ValueError("no permanent water in the AOI, so height above "
                         "drainage is undefined -- check the water layer")
    _, idx = ndimage.distance_transform_edt(~water_mask, return_indices=True)
    hand = dem - dem[idx[0], idx[1]]
    return (hand <= max_m), hand


def detect(flood_db, baseline_db, thresh, drop_db=3.0):
    """Water = dark in the flood image AND meaningfully darker than baseline.

    The change term is what removes permanent dark surfaces -- tarmac, airport
    aprons, dry sand, radar shadow -- which are dark in EVERY image and which a
    single-date threshold would happily label as flood.
    """
    dark = flood_db < thresh
    drop = (baseline_db - flood_db) > drop_db
    water = dark & drop
    water[~np.isfinite(flood_db) | ~np.isfinite(baseline_db)] = False
    return water


def despeckle(mask: np.ndarray, min_pixels: int = 12):
    """Drop connected components below min_pixels -- residual speckle, not flood."""
    from scipy import ndimage
    clean = ndimage.binary_opening(mask, structure=np.ones((3, 3)))
    lab, n = ndimage.label(clean)
    if n == 0:
        return clean
    sizes = ndimage.sum(clean, lab, range(1, n + 1))
    drop = np.flatnonzero(sizes < min_pixels) + 1
    clean[np.isin(lab, drop)] = False
    return clean
