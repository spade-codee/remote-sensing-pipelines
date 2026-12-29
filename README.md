# Geospatial analysis — remote sensing portfolio

Operational-style remote sensing built from open data, reproducible end to end,
with the methodology written down and the failure modes named.

Everything here runs headless against a stock **QGIS 3.44** install on macOS
(PyQGIS + GDAL 3.12), reading imagery **windowed over `/vsicurl/`** — full
scenes are never downloaded.

---

## 01 — Rapid flood mapping from Sentinel-1 SAR
**Niger–Benue confluence, Lokoja · 2022 Nigeria floods** → [details](01-flood/README.md)

Radar sees through cloud, which is why operational flood response (UNOSAT,
Copernicus EMS, IFRC) runs on SAR rather than optical imagery.

| Date | Flood extent | vs. normal channel |
|---|---:|---:|
| 2022-09-19 | 107.1 km² | 131 % |
| **2022-10-13** | **228.4 km²** | **279 %** |
| 2022-10-25 | 161.8 km² | 198 % |

At peak, **21,773 buildings — 18.8 % of those in the AOI — stood within 500 m of
detected flood water.**

![Flood peak, 13 October 2022](01-flood/out/preview_2022-10-13.jpg)

Three findings that came from distrusting a number rather than reporting it:

- **A self-calibrating threshold caught its own error.** Tile-based Otsu first
  returned −6.7 dB for water — physically absurd. The tile selector was picking
  forest/bare-soil edges, not water edges. Fixed, it returns −11.6 to −13.0 dB
  across three dates against a *measured* river value of −19.6 dB.
- **SAR is structurally blind to flooding inside settlements.** Built-up areas
  measure 3.7 dB *brighter* here (−5.4 vs −9.1 dB) because walls double-bounce.
  So "buildings in flood" is an artefact, not an exposure figure — proximity
  bands are reported instead.
- **Flooded-vegetation detection is confounded by phenology.** High ground that
  never flooded still rose +2.13 dB between a dry-season baseline and October,
  purely from wet-season biomass. A phenology-matched baseline (Sep–Oct of
  non-flood years) drops that offset to +0.44 dB and the threshold from +6.28 to
  +3.65 dB — and still detects nothing. A *controlled* negative: the floodplain
  is herbaceous, not woody, so the open-water extents are the total, not a
  lower bound.

## 02 — National grid collapse from space
**Nigeria · VIIRS/Black Marble nightlights** → *in progress*

---

## Layout

```
lib/        shared: STAC client, windowed Sentinel-1 access,
            flood detection, flooded-vegetation detection, render harness
01-flood/   numbered pipeline steps + methodology
02-grid/    nightlights showpiece
env.sh      headless QGIS environment
```

Code and small deliverables live here. Rasters and frame sequences are written
to an external volume via `GEO_DATA` (see `lib/paths.py`) — the repo stays at a
few MB.

## Running it

```bash
source env.sh          # exports $QPY, PROJ/GDAL data paths, vsicurl tuning
$QPY 01-flood/01_fetch.py
```

`env.sh` handles the non-obvious parts of QGIS-on-macOS: the bundled
interpreter needs `PYTHONPATH` rather than `PYTHONHOME` (the stdlib is laid out
flat), and `PROJ_DATA`/`GDAL_DATA` must point inside the app bundle or every
reprojection is silently wrong.

## Tests

The detection logic is tested on synthetic scenes, so it needs neither QGIS nor the imagery:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Rendering for motion

`lib/render.py` writes **separate PNG sequences with alpha per layer** —
terrain, water, flood — rather than a flat map, so each can be graded, glowed
and time-offset independently in Fusion/Resolve. Plates render at 1.5× delivery
with a fixed extent, so camera moves are 2D moves in post: no re-render, no
resampling artefacts.

## Data

Sentinel-1 RTC and JRC Global Surface Water and Copernicus DEM via Microsoft
Planetary Computer; building footprints from Google Open Buildings v3.
All open, all free.
