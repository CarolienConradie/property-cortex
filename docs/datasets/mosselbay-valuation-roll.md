# Mossel Bay valuation roll

| | |
|---|---|
| **Publisher** | Mossel Bay Municipality (`mbm12345`), "MB-Valuations" |
| **Endpoint** | `https://services2.arcgis.com/zuY4Mhfks1BWx36t/arcgis/rest/services/MB-Valuations/FeatureServer/0` |
| **Format** | ArcGIS FeatureServer, polygon layer |
| **Licence** | Public municipal data. No explicit licence published; used here for research. |
| **Refresh** | Roll-based, not a live feed |
| **Roll year** | 2022 (`Valuation_Effect_Date` = 2022-07-01, single date across the roll) |
| **Records** | 43,008 parcels; 41,583 carry a market value; **41,572 load after cleaning** |
| **Pipeline** | `orchestrator.run("valuation_roll_mosselbay")` |

The largest and cleanest of the three sources: values and geometry share one
layer, SG codes are well formed, and extents are in consistent units.

## Fields requested

`SG21CDE`, `Market_Value`, `Effective_Extents`, `Category`, `Land_Use_Name`,
`Full_Street_Address`, `Township_Name`, `ERFNO`, `Valuation_Effect_Date`, `Unit`,
plus server-computed centroid in EPSG:4326.

**This service publishes no owner column at all** — the only one of the three
that doesn't. The allowlist is still explicit, and the denylist assertion still
applies, but there is nothing sensitive to exclude here.

## Sectional title

`Unit` is `'0'` for ordinary erven and a unit number for sectional-title schemes,
so it feeds the same unit-code reconstruction used for Theewaterskloof. In
practice this roll produced no scheme-parent duplicates, and only 11 multi-polygon
parcels needed merging.

## Known problems

- **Single roll year**, as with the other two, so no temporal holdout is possible.
- **Value range is wide** — R1,000 to R387.8m, with a median of R885,000. The
  maximum is roughly double Theewaterskloof's, reflecting coastal and industrial
  property along the Garden Route.
- **2022 roll** sits between Theewaterskloof's 2018 and Oudtshoorn's 2023, so
  cross-town comparisons still confound geography with up to five years of price
  movement.
