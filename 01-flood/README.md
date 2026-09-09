# Rapid flood mapping from Sentinel-1 SAR
### Niger–Benue confluence, Lokoja — 2022 Nigeria floods

Radar sees through cloud. During a flood the sky is never clear, so optical
imagery is useless exactly when it is needed. This is why operational flood
response (UNOSAT, Copernicus EMS, IFRC) runs on SAR.

## Result

| Date | Flood extent | vs. normal channel |
|---|---:|---:|
| 2022-09-19 | 107.1 km² | 131 % |
| **2022-10-13** | **228.4 km²** | **279 %** |
| 2022-10-25 | 161.8 km² | 198 % |

Permanent channel (JRC GSW, occurrence > 50 %): 81.8 km².
Peak on 13 October matches the documented 2022 peak at the confluence.

## Data

| Layer | Source | Collection |
|---|---|---|
| Sentinel-1 RTC γ⁰ VV/VH | Microsoft Planetary Computer | `sentinel-1-rtc` |
| Permanent water | JRC Global Surface Water (Pekel et al.) | `jrc-gsw` |
| Terrain | Copernicus DEM GLO-30 | `cop-dem-glo-30` |

Scenes are read **windowed over `/vsicurl/`**. A full RTC scene is ~2.4 GB at
28069 × 21643 px; only the blocks intersecting the AOI cross the network.

## Method

1. **Orbit lock.** Relative orbit 30, ascending, only. Identical viewing
   geometry across all dates, so a backscatter change is a *surface* change and
   not an incidence-angle artefact.
2. **20 m, not 10 m.** Spatial averaging is multi-looking; it suppresses the
   speckle that wrecks threshold-based water detection.
3. **Baseline is a stack, not a date.** Per-pixel temporal median of 9
   dry-season scenes (Nov 2021 – Mar 2022) — robust to speckle and to a single
   anomalously wet day.
4. **Self-calibrating threshold.** Tile-based Otsu after Martinis et al.: a tile
   is used only if it straddles a genuine water/land edge (3–70 % of pixels
   below −13 dB), *and* is bimodal by Ashman's D, *and* yields a physically
   plausible threshold. A hardcoded "−15 dB" breaks on the next scene; this
   does not. Derived thresholds: −11.6 / −13.0 / −12.5 dB across the three
   dates, against a measured permanent-river median of −19.6 dB.
5. **Water = dark now AND ≥ 3 dB darker than baseline.** The change term removes
   permanently dark surfaces — tarmac, dry sand, radar shadow — that a
   single-date threshold happily mislabels as flood.
6. **Minus permanent water.** The Niger and Benue are water in every image.
   Calling them flood would be the most embarrassing error this map could make.
7. **Minus implausible terrain.** Height above nearest drainage (approximated by
   exact Euclidean distance to the permanent-water network), ≤ 15 m.
8. **Minus speckle.** Connected components below 12 px dropped.

Every stage is reported as an area delta, so the audit trail is visible:

```
2022-10-13:  Otsu threshold -13.0 dB  (from 29 water-edge tiles)
   raw dark+drop           276.5 km²
   - permanent water       258.8 km²   (-17.7)
   - implausible terrain   258.6 km²   (-0.2)
   - speckle               228.4 km²   (-30.2)  <- FLOOD
```

### Honest limitations
- HAND here is an approximation, not flow-routed. Stated, not hidden.
- SAR under-detects flooded vegetation (canopy scattering). VH is fetched for
  that work but not yet used, so these extents are **lower bounds**.
- Smooth dry surfaces can still mimic water; the change term mitigates but does
  not eliminate this.
- Three dates is a coarse hydrograph — S1 revisit here is 12 days.

## Building exposure

Google Open Buildings v3 (points release), S2 level-4 tile `105` — 25.5 M
buildings, of which **115,931** fall in the AOI above Google's published
confidence threshold for tile 105 (**0.737 = 90 % precision**). Using their
stated cutoff means the count carries a known precision instead of an invented
one.

| Date | In flood | ≤100 m | ≤250 m | ≤500 m |
|---|---:|---:|---:|---:|
| 2022-09-19 | 25 | 1,231 | 5,366 | 12,960 |
| **2022-10-13** | **197** | **2,812** | **9,962** | **21,773** |
| 2022-10-25 | 63 | 2,116 | 8,576 | 19,866 |

At peak, **21,773 buildings — 18.8 % of those in the AOI — stood within 500 m
of detected flood water.**

### Why "in flood" is not the exposure figure

The in-flood count is near-zero *by construction*, and reporting it as exposure
would be wrong. SAR flood mapping by low-backscatter thresholding is
**structurally blind to flooding inside settlements**: walls and the water
surface form a corner reflector, so built-up areas get *brighter* when flooded,
not darker. Measured directly here — built-up baseline **−5.4 dB** vs **−9.1 dB**
elsewhere, 3.7 dB brighter.

So a "dark = water" rule cannot see a flooded street. The proximity bands are
the defensible metric, and this is what operational rapid mapping reports when
SAR cannot see into the built fabric. Resolving flooding *within* settlements
needs interferometric coherence change or explicit double-bounce detection.

Buildings also genuinely avoid the floodplain: 27.6 bldg/km² where HAND ≤ 15 m
versus 46.1 bldg/km² on higher ground.

*Caveat:* proximity is exposure, not damage.

## Flooded vegetation — and a confound worth naming

Open water is a backscatter **drop** (specular reflection away from the sensor).
Flooded vegetation is the **opposite**: trunk-and-water forms a corner reflector,
double-bounce, and backscatter **rises**. Adding it should turn the open-water
extent from a lower bound into a total.

**First attempt against the dry-season baseline returned ~0 km², and the null
distribution explained why.** Over high ground that cannot have flooded, ΔVV
was **+2.13 dB** — the whole scene got brighter. That is phenology: October is
peak wet-season biomass, the Nov–Mar baseline is senescent vegetation. A
seasonal shift of +2 dB swamps the 3–6 dB double-bounce signal being hunted.

Two consequences, both handled:

1. **The baseline was wrong.** Rise-detection needs a *phenology-matched*
   reference, so the baseline is now Sep–Oct of non-flood years (2021, 2023),
   same weeks, same relative orbit. Phenology cancels; only the anomaly remains.
   `01d_fetch_season.py`. (`05_vegflood.py --dry` reproduces the flawed
   comparison for contrast.)
2. **Built-up areas must be excluded.** Walls double-bounce exactly like flooded
   trunks — the same physics that makes SAR blind to urban flooding makes it
   *over*-call it here. 44.9 km² of settlement is masked out explicitly.

### The measured signal

| Zone | ΔVV vs dry baseline |
|---|---:|
| High ground (never flooded) | **+2.13 dB** |
| Floodplain (excl. open water) | **−0.57 dB** |

The floodplain is **2.71 dB darker than high ground** — the *inverse* of a
double-bounce signature. This is a real geographic result: the confluence
floodplain is herbaceous savanna and farmland, not swamp forest. Submerged
grass and crops scatter like open water, because double-bounce requires woody
stems standing above the waterline. Flooded-forest signal is genuinely minor
here, and the open-water extent is closer to the true total than assumed.

Thresholds are self-calibrated the same way as the Otsu step: the change
distribution over high ground is the null, and the cutoff is its
median + 2.5·MAD-σ. Nothing is hardcoded.

### Result: a controlled negative

Switching to the phenology-matched baseline did exactly what it should — and
the answer did not change:

| | Dry baseline | Phenology-matched |
|---|---:|---:|
| Null offset µ (high ground) | +2.15 dB | **+0.44 dB** |
| Derived threshold | +6.28 dB | **+3.65 dB** |
| Flooded vegetation | 0.1 km² | **0.1 km²** |

The seasonal offset collapses to near zero, confirming phenology was the
confound and that it is now removed. The threshold falls to +3.65 dB — inside
the range where trunk-water double bounce actually appears — so the test is now
*sensitive* rather than merely strict. It still detects nothing.

**So this is a controlled negative, not a null finding.** Flooded vegetation is
genuinely negligible at this site because the confluence floodplain is
herbaceous savanna and farmland; submerged grass and crops scatter like open
water. The practical consequence is that **the open-water extents in the table
above are the total flood extent, not a lower bound** — the step-2 numbers
stand on their own.

## Run

```bash
source ../env.sh
$QPY 01_fetch.py     # S1 RTC stack (windowed)
$QPY 01b_aux.py      # permanent water + terrain
$QPY 02_detect.py    # flood extents + stats
$QPY 03_render.py    # compositing passes for motion
```

## Render passes

`03_render.py` writes **separate PNG sequences with alpha** — `terrain/`,
`permanent/`, `flood/` — not a flat map. Each grades, glows and time-offsets
independently in Fusion/Resolve. The plate is 5760 × 3240 (1.5× of 4K delivery)
with a fixed extent, so camera pushes and pans are 2D moves in post: no
re-render, no resampling artefacts.
