"""Step 2 -- detect grid collapses from the nightly city series.

The problem with absolute radiance: it swings 2x night to night from moonlight
and cloud, which dwarfs the signal we want. Lagos measured 94,339 / 51,393 /
45,131 on three consecutive normal nights.

The fix is a ratio against control cities read from THE SAME granule on the
same night. Moonlight, atmospheric state and viewing geometry are shared, so
they divide out. Ghana and Cameroon run independent grids; Benin, Togo and
Niger import Nigerian power and are deliberately excluded from the reference.

An event is a night where the Nigeria/control ratio drops far below its own
recent behaviour -- a robust z-score against a trailing median, so a gradual
seasonal drift does not register and a sudden national drop does.
"""
import sys, os, json, argparse
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import numpy as np
import paths

P = paths.project("02-grid")


def load(path):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    rows.sort(key=lambda r: r["date"])
    return rows


def common_cities(rows, min_frac=0.85):
    """Cities present on at least min_frac of nights.

    A granule does not always reach every site, and summing a DIFFERENT set of
    cities each night makes the totals incomparable -- Kano dropping out would
    look exactly like Kano going dark. So fix the city set first, then use only
    nights where every one of them was actually measured. Comparability comes
    from an identical basket, not from a bbox coverage fraction.
    """
    from collections import Counter
    n = len(rows)
    cnt = Counter(k for r in rows for k in r["cities"])
    keep = {k for k, v in cnt.items() if v >= min_frac * n}
    roles = {}
    for r in rows:
        for k, v in r["cities"].items():
            roles.setdefault(k, v["role"])
    tgt = sorted(k for k in keep if roles[k] == "target")
    ctl = sorted(k for k in keep if roles[k] == "control")
    cpl = sorted(k for k in keep if roles[k] == "coupled")
    return tgt, ctl, cpl, cnt, n


def series(rows, tgt, ctl, cpl):
    """Per-night Nigeria/control ratio over an IDENTICAL basket of cities."""
    out = []
    need = set(tgt) | set(ctl)
    for r in rows:
        c = r["cities"]
        if not need.issubset(c):
            continue
        t  = float(np.sum([c[k]["sum"] for k in tgt]))
        ct = float(np.sum([c[k]["sum"] for k in ctl]))
        if ct <= 0:
            continue
        cp = float(np.sum([c[k]["sum"] for k in cpl if k in c])) if cpl else float("nan")
        out.append({"date": r["date"], "utc": r["utc"],
                    "nigeria": t, "control": ct, "coupled": cp,
                    "ratio": t / ct,
                    "per_city": {k: v["sum"] for k, v in c.items()}})
    return out


def anomalies(s, window=21, z=-2.5):
    """Robust z-score of the ratio against a trailing median/MAD."""
    r = np.array([x["ratio"] for x in s])
    ev = []
    for i in range(len(r)):
        lo = max(0, i - window); hist = r[lo:i]
        if hist.size < 8:
            continue
        med = np.median(hist)
        mad = 1.4826 * np.median(np.abs(hist - med))
        if mad <= 0:
            continue
        zi = (r[i] - med) / mad
        s[i]["z"] = float(zi); s[i]["baseline"] = float(med)
        s[i]["drop_pct"] = float(100 * (r[i] - med) / med)
        if zi <= z:
            ev.append(s[i])
    return ev


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", default=os.path.join(P["work"], "city_series.jsonl"))
    ap.add_argument("--z", type=float, default=-2.5)
    a = ap.parse_args()

    rows = load(a.series)
    tgt, ctl, cpl, cnt, n = common_cities(rows)
    print(f"{n} nights sampled")
    print(f"  targets  ({len(tgt)}): {', '.join(tgt)}")
    print(f"  controls ({len(ctl)}): {', '.join(ctl)}")
    print(f"  coupled  ({len(cpl)}): {', '.join(cpl)}   [excluded from reference]")
    drop = [f"{k} {v}/{n}" for k, v in cnt.most_common() if v < 0.85 * n]
    if drop: print(f"  dropped (sparse): {', '.join(drop)}")
    s = series(rows, tgt, ctl, cpl)
    print(f"  -> {len(s)} nights with the complete basket")
    if len(s) < 15:
        print("not enough nights yet"); sys.exit()

    r = np.array([x["ratio"] for x in s])
    print(f"Nigeria/control ratio: med={np.median(r):.3f} "
          f"p10={np.percentile(r,10):.3f} p90={np.percentile(r,90):.3f}")
    nig = np.array([x["nigeria"] for x in s]); ctl = np.array([x["control"] for x in s])
    print(f"  raw Nigeria radiance varies {nig.max()/nig.min():.1f}x night to night")
    print(f"  the ratio varies only      {r.max()/r.min():.1f}x  <- moon/cloud divided out")

    ev = anomalies(s, z=a.z)
    print(f"\n=== {len(ev)} candidate collapse nights (z <= {a.z}) ===")
    for e in sorted(ev, key=lambda x: x["z"]):
        print(f"  {e['date']}  z={e['z']:+.1f}  ratio {e['ratio']:.3f} "
              f"vs baseline {e['baseline']:.3f}   ({e['drop_pct']:+.0f}%)")

    with open(os.path.join(P["out"], "grid_events.json"), "w") as fh:
        json.dump({"method": "Nigeria/control-city radiance ratio, same granule; "
                             "robust z vs 21-night trailing median (MAD)",
                   "controls": "Ghana + Cameroon (independent grids); Benin/Togo/Niger "
                               "excluded as they import Nigerian power",
                   "n_nights": len(s),
                   "events": [{k: e[k] for k in ("date","utc","ratio","baseline","z","drop_pct")}
                              for e in sorted(ev, key=lambda x: x["date"])]}, fh, indent=2)
    print(f"\nwrote {P['out']}/grid_events.json")
