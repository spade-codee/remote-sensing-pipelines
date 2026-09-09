# Nigeria's electricity grid, seen from orbit
### Daily VIIRS DNB nightlights · *in progress*

Nigeria's national grid has collapsed repeatedly. The premise: a national
blackout is visible from space, and the events can be **detected from the data**
rather than illustrated from a list of known dates.

## Data access — the interesting part

NASA's **Black Marble (VNP46A2)** is the right product: daily, gap-filled,
moonlight-corrected. It sits behind an Earthdata login. **EOG** (Colorado School
of Mines) has moved behind a Keycloak login too. Both were dead ends.

The open path is the public **`globalnightlight`** S3 bucket, which carries raw
VIIRS DNB granules as **georeferenced COGs** — WGS84, 15 arcsec (~500 m), tiled
256×256 with 5 overview levels. No authentication, and readable windowed over
`/vsicurl/` exactly like Sentinel-1.

```
npp_YYYYMM/SVDNB_npp_dYYYYMMDD_tHHMMSSS_..._oebc_ops.rade9.co.tif   radiance
npp_YYYYMM/GDNBO_npp_...lines.co.tif / ...samples.co.tif            geolocation
```

Coverage runs 2012→present. **The trade is that this is raw radiance: no lunar
correction and no cloud mask.** Both have to be handled rather than assumed away.

### Finding the right granule

Granules are ~5-minute swath segments, so most of the ~138 per night are
irrelevant. The night overpass over longitude *L* is near 01:30 local solar,
i.e. `UTC ≈ 01:30 − L/15`. For Nigeria (~7°E) that predicts **01:03 UTC**, and
the passes bracket it at 00:14/00:20 and 01:56/02:02. `lib/viirs.py` uses this
to narrow header probes from 138 granules to a handful.

## What the first mosaic showed

![Nigeria, 1 October 2024](out/nigeria_nightlights_2024-10-01.jpg)

Three problems, all visible, all now designed around:

1. **Do not mix orbits.** The vertical seam in the left third is the boundary
   between the 00:20 and 01:56 passes — ~100 minutes apart, different
   atmosphere and moon state. One orbit per night.
2. **Cloud contamination is severe.** The diffuse glow on the right and
   bottom-right is city light scattering off cloud tops, not more light.
3. **Stray-light artefacts** appear as horizontal bars.

Radiometrically it is sound: 558,183 lit pixels (>1 nW/cm²/sr), and the
brightest feature in the country is **Niger Delta gas flaring at 6,392
nW/cm²/sr** (6.98°E, 4.93°N) — roughly 100× a city centre.

## Design consequences

**Full-country mosaics cost ~331 s each — too slow for a nightly time series.**
Detecting a grid collapse does not need them: it needs radiance integrated over
city footprints, which is a handful of tiny windowed reads per night. Full
mosaics are reserved for hero frames of the motion piece.

**Handling moon and cloud without a correction product.** Rather than modelling
lunar irradiance, compare Nigerian cities against **regional control cities on
the same night, in the same granule** (Accra, Cotonou, Niamey, Douala).
Moonlight and large-scale atmosphere affect both; a national grid failure does
not. The control ratio isolates the grid signal and is more defensible than an
absolute-radiance threshold.

## Status

- [x] Auth-free daily DNB access proven, granule discovery working
- [x] Nigeria mosaic + first render
- [ ] City-window nightly sampling (fast path)
- [ ] Control-ratio anomaly detection
- [ ] Motion piece
