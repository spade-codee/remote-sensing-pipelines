import numpy as np
import pytest

import flood

WATER, LAND = -19.0, -8.0


def scene(shape=(512, 512), seed=1):
    """Water in the left third, land elsewhere, with 1 dB of noise."""
    rng = np.random.default_rng(seed)
    db = np.full(shape, LAND)
    water = np.zeros(shape, bool)
    for x in range(0, shape[1], 256):
        water[:, x:x + 85] = True
    db[water] = WATER
    return db + rng.normal(0, 1.0, shape), water


def test_threshold_lands_between_water_and_land():
    db, _ = scene()
    thr, n, _ = flood.tiled_otsu(db)
    assert n == 4
    assert WATER < thr < LAND


def test_land_only_scene_gives_no_threshold():
    db = np.random.default_rng(0).normal(LAND, 1.0, (512, 512))
    thr, n, _ = flood.tiled_otsu(db)
    assert np.isnan(thr) and n == 0


def test_tile_cap_samples_the_whole_scene():
    db, _ = scene((1024, 256))
    db[512:] += 2.0                       # the south has a different threshold
    _, _, every = flood.tiled_otsu(db)
    _, n, kept = flood.tiled_otsu(db, max_tiles=2)
    assert n == 2
    assert kept == [every[0], every[-1]]


def test_detect_needs_both_dark_and_drop():
    base = np.array([[LAND, WATER, LAND, np.nan]])
    now = np.array([[WATER, WATER, LAND, WATER]])
    # new water, permanently dark, still land, no baseline
    assert flood.detect(now, base, -13.0).tolist() == [[True, False, False, False]]


def test_despeckle_drops_small_blobs_only():
    mask = np.zeros((40, 40), bool)
    mask[2:5, 2:5] = True                 # 9 px
    mask[20:30, 20:30] = True             # 100 px
    out = flood.despeckle(mask, min_pixels=12)
    assert not out[2:5, 2:5].any() and out[20:30, 20:30].all()


def test_hand_masks_high_ground():
    dem = np.array([[10.0, 12.0, 40.0]])
    ok, hand = flood.hand_lite(dem, np.array([[True, False, False]]))
    assert ok.tolist() == [[True, True, False]]
    assert hand.tolist() == [[0.0, 2.0, 30.0]]


def test_hand_without_drainage_fails_loudly():
    with pytest.raises(ValueError, match="no permanent water"):
        flood.hand_lite(np.zeros((3, 3)), np.zeros((3, 3), bool))
