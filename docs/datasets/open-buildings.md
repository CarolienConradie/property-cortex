# Google Open Buildings v3

| | |
|---|---|
| **Publisher** | Google Research |
| **Endpoint** | `https://storage.googleapis.com/open-buildings-data/v3/polygons_s2_level_4_gzip/1dd_buildings.csv.gz` |
| **Format** | Gzipped CSV, one row per detected building: centre, area, confidence, WKT outline. One file per S2 level-4 cell; tile `1dd` is 0.32 GB and covers all four roll municipalities |
| **Licence** | Dual: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) or [ODbL v1.0](https://opendatacommons.org/licenses/odbl/1-0/), at the user's choice. Attribution required; see below |
| **Vintage** | Inference run May 2023, on satellite imagery of varying date — some locations use imagery several years older |
| **Coverage here** | The four South African roll municipalities' extents plus a 1 km margin |
| **Records** | 370,683 footprints loaded, of 3.29m in the tile |
| **Pipeline** | `scripts/load_open_buildings.py` → `building_footprints`; `scripts/load_parcel_geometries.py` → `parcel_geometries`; `scripts/build_building_features.py` → `property_building_features` |

## Why it is here

The valuation rolls describe land: extent, location, and a rating category. They say
nothing about what stands on the plot, so a cottage and a mansion on the same size of
erf were identical to the model, which compressed its predictions toward the middle of
the market. Footprints are the nearest open substitute for building size.

## Attribution

> This project uses the Open Buildings dataset (v3) by Google Research, available under
> CC BY 4.0 and ODbL v1.0. W. Sirko et al., "Continental-Scale Building Detection from
> High Resolution Satellite Imagery", arXiv:2107.12283, 2021.

## What is wrong with it

**The recommended confidence floor keeps almost nothing here.** Google publishes a
per-tile confidence threshold for each precision level. For tile `1dd`:

| Precision | Confidence ≥ | Buildings kept (whole tile) |
|---|---:|---:|
| 90% (recommended) | 0.961 | 1,145 |
| 85% | 0.824 | 1.14m |
| 80% | 0.781 | 1.74m |

The 90% floor would leave the features empty. Features are built at the **80% floor**,
so roughly one retained detection in five may not be a building. Confidence is stored
unfiltered, so a different floor needs a rebuild of the features, not a re-download.

**It is checked against something it never saw.** The roll's own rating category
records whether a residential plot is built on. At the 80% floor, 85% of plots the roll
calls improved show at least one building, against 15% of plots it calls vacant; among
built plots, footprint area tracks roll value with a Spearman correlation of 0.76. The
15% on vacant plots are false detections, outbuildings, and rolls older than the imagery.

**Buildings are assigned by their centre point.** A footprint belongs to the parcel its
centre falls inside, so a building straddling a boundary counts once rather than twice.

**Sectional-title units share their scheme's outline.** 568 Theewaterskloof units take
their parent parcel's outline, as the roll ingest already does for their position, so
every unit in a scheme carries the whole building's footprint.

**Oudtshoorn has no parcel outlines.** Its ArcGIS service (`Oudtshoorn_Valuation_Spatial`,
Garden Route District GIS) was emptied in August 2026 — the layer still exists with zero
features. The publisher's sibling `Oudtshoorn_Valuations` service holds the roll as a
table with no geometry. Its 17,843 properties therefore have no building features, and
reach the model as missing rather than as "no buildings". The roll values already
loaded are unaffected, but the Oudtshoorn roll cannot currently be re-ingested.
