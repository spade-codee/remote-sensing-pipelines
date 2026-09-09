"""Step 1c -- dry-season VH, needed as the baseline for flooded-vegetation work.

Open water is detected by a backscatter DROP. Flooded vegetation is the
opposite: water under a canopy forms a trunk-water corner reflector and
backscatter RISES. Detecting a rise requires a per-pixel baseline in the same
polarisation, so the dry VH stack is not optional.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import stac, s1, paths

AOI=[6.55,7.60,7.05,8.05]; RES=20; ORBIT=30
WORK = paths.project("01-flood")["work"]
DRY  = "2021-11-15/2022-03-15"

items = stac.search(stac.PLANETARY, ["sentinel-1-rtc"], bbox=AOI, datetime=DRY)
keep = sorted([i for i in items
               if i["properties"].get("sat:relative_orbit")==ORBIT
               and i["properties"].get("sat:orbit_state")=="ascending"],
              key=lambda i: i["properties"]["datetime"])
print(f"dry VH: {len(keep)} scenes on relative orbit {ORBIT}")
for it in keep:
    date=it["properties"]["datetime"][:10]
    dst=os.path.join(WORK,"dry",f"{date}_vh.tif")
    t0=time.time(); s1.fetch_window(it,"vh",AOI,dst,res=RES)
    print(f"   {date} vh  {os.path.getsize(dst)/1e6:5.1f} MB  {time.time()-t0:5.1f}s", flush=True)
print("done")
