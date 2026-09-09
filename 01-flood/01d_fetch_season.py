"""Step 1d -- phenology-matched baseline: Sep-Oct of NON-flood years (2021, 2023).

Comparing October 2022 against a Nov-Mar dry baseline conflates flooding with
seasonal growth: measured here, high ground alone rose +2.13 dB between the two
seasons purely from wet-season biomass. A rise-based detector cannot survive
that confound.

The fix is a baseline from the SAME weeks of the year in years without the
exceptional flood, so phenology cancels and only the anomaly remains.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import stac, s1, paths

AOI=[6.55,7.60,7.05,8.05]; RES=20; ORBIT=30
WORK = paths.project("01-flood")["work"]
YEARS = (2021, 2023)          # 2022 excluded (the event); 2024 also had major floods

todo=[]
for yr in YEARS:
    items = stac.search(stac.PLANETARY, ["sentinel-1-rtc"], bbox=AOI,
                        datetime=f"{yr}-09-15/{yr}-10-31")
    keep = [i for i in items
            if i["properties"].get("sat:relative_orbit")==ORBIT
            and i["properties"].get("sat:orbit_state")=="ascending"]
    print(f"{yr}: {len(keep)} scenes")
    todo += keep
todo.sort(key=lambda i: i["properties"]["datetime"])
print(f"total {len(todo)} scenes x 2 polarisations\n")

for it in todo:
    date=it["properties"]["datetime"][:10]
    for pol in ("vv","vh"):
        dst=os.path.join(WORK,"season",f"{date}_{pol}.tif")
        t0=time.time(); s1.fetch_window(it,pol,AOI,dst,res=RES)
        print(f"   {date} {pol}  {os.path.getsize(dst)/1e6:5.1f} MB  {time.time()-t0:5.1f}s", flush=True)
print("done")
