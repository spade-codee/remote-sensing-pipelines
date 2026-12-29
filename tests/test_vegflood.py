import numpy as np

import vegflood


def inputs(rise=5.0):
    rng = np.random.default_rng(3)
    shape = (100, 100)
    vv_base = np.full(shape, -10.0) + rng.normal(0, 0.3, shape)
    vh_base = np.full(shape, -16.0) + rng.normal(0, 0.3, shape)
    terrain_ok = np.zeros(shape, bool)
    terrain_ok[:50] = True                # the other half is the dry null
    vv_flood, vh_flood = vv_base + rng.normal(0, 0.3, shape), vh_base.copy()
    vv_flood[:20] += rise
    none = np.zeros(shape, bool)
    return dict(vv_flood=vv_flood, vv_base=vv_base, vh_flood=vh_flood, vh_base=vh_base,
                open_water=none, built_up=none.copy(), terrain_ok=terrain_ok)


def test_finds_double_bounce_on_the_floodplain():
    mask = vegflood.detect(**inputs())["mask"]
    assert mask[:20].mean() > 0.95 and mask[20:].mean() < 0.02


def test_built_up_areas_are_never_flagged():
    args = inputs()
    args["built_up"][:20, :50] = True     # walls give the same signal
    assert not vegflood.detect(**args)["mask"][:20, :50].any()


def test_scene_wide_drift_is_not_flooding():
    args = inputs(rise=0.0)
    args["vv_flood"] = args["vv_flood"] + 2.0
    out = vegflood.detect(**args)
    assert out["threshold_db"] > 2.0 and out["mask"].mean() < 0.02


def test_too_little_dry_ground_returns_none():
    args = inputs()
    args["terrain_ok"][:] = True
    assert vegflood.detect(**args) is None
