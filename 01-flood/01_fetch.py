"""Step 1 -- assemble the Sentinel-1 RTC stack for the 2022 Niger-Benue flood.

Design decisions that matter:
  * relative orbit 30 ONLY -- identical viewing geometry across all dates, so a
    backscatter change is a surface change, not an incidence-angle artifact.
  * 20 m, not 10 m -- spatial averaging is multi-looking; it suppresses the
    speckle that wrecks threshold-based water detection.
  * dry-season BASELINE is a stack, not a single date -- a per-pixel temporal
    median is robust to speckle and to one-off wet days.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import stac, s1, paths

AOI  = [6.55, 7.60, 7.05, 8.05]        # Niger-Benue confluence at Lokoja
RES   = 20
ORBIT = 30
WORK  = paths.project("01-flood")["work"]   # -> external volume

DRY   = "2021-11-15/2022-03-15"        # central Nigeria dry season
FLOOD = "2022-09-15/2022-10-31"        # 2022 flood peak


def pick(window, label):
    items = stac.search(stac.PLANETARY, ["sentinel-1-rtc"], bbox=AOI, datetime=window)
    keep = [i for i in items if i["properties"].get("sat:relative_orbit") == ORBIT
            and i["properties"].get("sat:orbit_state") == "ascending"]
    print(f"{label}: {len(items)} scenes -> {len(keep)} on relative orbit {ORBIT}")
    return sorted(keep, key=lambda i: i["properties"]["datetime"])


def grab(items, subdir, asset="vv"):
    out = []
    for it in items:
        date = it["properties"]["datetime"][:10]
        dst  = os.path.join(WORK, subdir, f"{date}_{asset}.tif")
        t0 = time.time()
        s1.fetch_window(it, asset, AOI, dst, res=RES)
        mb = os.path.getsize(dst) / 1e6
        print(f"   {date} {asset}  {mb:6.1f} MB  {time.time()-t0:5.1f}s")
        out.append(dst)
    return out


if __name__ == "__main__":
    print(f"AOI {AOI}  res={RES}m  crs={s1.utm_crs_for(AOI)}\n")
    dry   = pick(DRY,   "dry baseline")
    flood = pick(FLOOD, "flood peak  ")

    print("\n-- fetching dry baseline (VV) --");  grab(dry,   "dry")
    print("\n-- fetching flood (VV) --");         grab(flood, "flood")
    print("\n-- fetching flood (VH, for flooded-vegetation work) --")
    grab(flood, "flood", asset="vh")

    tot = sum(os.path.getsize(os.path.join(r, f))
              for r, _, fs in os.walk(WORK) for f in fs) / 1e6
    print(f"\ntotal on disk: {tot:.0f} MB")
