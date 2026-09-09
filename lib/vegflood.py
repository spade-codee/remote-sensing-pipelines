"""Flooded-vegetation detection from Sentinel-1 dual-pol.

Open water and flooded vegetation are OPPOSITE signals:

  open water         specular reflection away from the sensor  -> backscatter DROPS
  flooded vegetation trunk/stem + water surface form a corner
                     reflector (double bounce)                 -> backscatter RISES

Double bounce is strongly co-polarised, so VV rises more than VH and the
VV-VH ratio widens. That is the signature we look for.

THE TRAP: buildings produce double bounce too, and a flooded street is
radiometrically similar to flooded forest. Any rise-based detector will
happily label a settlement as flooded vegetation. Built-up areas must be
masked explicitly -- this module requires that mask, it does not assume one.
"""
from __future__ import annotations
import numpy as np


def null_threshold(delta, null_mask, k=2.5):
    """Derive a change threshold from terrain that CANNOT have flooded.

    Rather than hardcoding "+2 dB", take the distribution of change over high
    ground (which did not flood) as the null. Anything beyond k sigma of that
    is a real change and not scene-wide radiometric drift or speckle.

    Returns (threshold, mu, sigma).
    """
    v = delta[null_mask & np.isfinite(delta)]
    if v.size < 1000:
        return np.nan, np.nan, np.nan
    # robust moments -- the null should not be skewed by residual real change
    mu = float(np.median(v))
    sigma = float(1.4826 * np.median(np.abs(v - mu)))     # MAD -> sigma
    return mu + k * sigma, mu, sigma


def detect(vv_flood, vv_base, vh_flood, vh_base,
           open_water, built_up, terrain_ok,
           veg_floor_db=-20.0, k=2.5, require_ratio_rise=True):
    """Flooded vegetation mask.

    vv_*, vh_*     : dB arrays
    open_water     : already-detected open water (excluded -- different mechanism)
    built_up       : settlement mask (excluded -- double bounce off walls)
    terrain_ok     : plausible flooding terrain (HAND)
    veg_floor_db   : baseline VH must exceed this, i.e. vegetation is actually
                     present. Bare soil and smooth surfaces are ruled out.
    """
    d_vv = vv_flood - vv_base
    d_vh = vh_flood - vh_base
    ratio_base  = vv_base  - vh_base            # dB difference == linear ratio
    ratio_flood = vv_flood - vh_flood
    d_ratio = ratio_flood - ratio_base

    # null = high ground that cannot have flooded
    null = (~terrain_ok) & np.isfinite(d_vv) & ~built_up
    thr, mu, sigma = null_threshold(d_vv, null, k=k)
    if not np.isfinite(thr):
        return None

    vegetated = vh_base > veg_floor_db
    rise      = d_vv > thr
    mask = rise & vegetated & terrain_ok & ~open_water & ~built_up
    if require_ratio_rise:
        mask &= d_ratio > 0                     # co-pol rose faster than cross-pol
    mask[~np.isfinite(d_vv) | ~np.isfinite(d_vh)] = False

    return {"mask": mask, "threshold_db": thr, "null_mu": mu, "null_sigma": sigma,
            "d_vv": d_vv, "d_ratio": d_ratio}


def built_up_mask(building_rows, building_cols, shape, window=15, density=0.35):
    """Locally dense building centroids -> built-up. Uses the same footprint
    data as the exposure step, so the two stages stay consistent."""
    from scipy import ndimage
    dens = np.zeros(shape, "float32")
    np.add.at(dens, (building_rows, building_cols), 1.0)
    return ndimage.uniform_filter(dens, size=window) > density
