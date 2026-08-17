# Theewaterskloof valuation roll

| | |
|---|---|
| **Publisher** | Theewaterskloof Municipality (`Theewateradmin`), "TWK Public Viewer" |
| **Endpoint** | `https://services9.arcgis.com/AarM6gZFl53xSKrw/arcgis/rest/services/TWK_Public_Viewer/FeatureServer` |
| **Layers used** | `7` (roll, non-spatial table) joined to `30` (cadastral geometry) |
| **Licence** | Public municipal data. No explicit licence published; used here for research with owner and account data excluded. |
| **Refresh** | Roll-based, not a live feed |
| **Roll year** | 2018/19 (`fin_year = 201819`, effective 2018-07-01) |
| **Records** | 19,399 rows; 18,565 with a market value; **17,105 load after cleaning** |
| **Pipeline** | `orchestrator.run("valuation_roll_theewaterskloof")` |

## Fields requested

From layer 7: `sgnumberonly21digits`, `market_value`, `deeds_extent`,
`rates_category`, `use_category`, `surburb` *(the service spells it this way)*,
`erf_number`, `effective_date`, `scheme_unit_no`.
From layer 30: `sg21_code` plus centroid only.

**Deliberately not requested**: `owner`, and everything on layer 30 beyond the join
key — that layer also publishes `balance_30_days` … `balance_plus90_days`,
`indigent`, `consumption_electricity` and `consumption_water` per property. Layer 7
additionally publishes `valuer_name`, which is excluded by the same denylist.

## The two-layer join

Layer 7 has no geometry (`geometryType: null`); layer 30 has no values. They join on
the 21-digit SG code:

- **89.3%** of valued rows match a cadastral parcel exactly
- **95.5%** match once sectional-title units fall back to their parent parcel
- Rows that match only via the parent are recorded as `location_accuracy =
  'parent_parcel'` and measurably underperform (93% vs 71% median error)

## Sectional title

The feed publishes each scheme **twice**: once as the whole building
(`scheme_unit_no` null) and once per unit. Both share the scheme's SG code with the
last five digits zeroed.

The pipeline drops the scheme parent wherever units exist — municipal rolls rate the
units, and keeping both would count the same structure twice — and rebuilds a
distinct 21-digit code per unit by writing the unit number back into the last five
digits, which is where it belongs.

## Known problems

- **1,679 valued rows have no matching geometry** at any level and are dropped.
- **460 rows have no SG code.**
- **Single roll year**, so no temporal analysis is possible.
- **Roll is 2018/19**, five years older than Oudtshoorn's, which confounds part of
  any cross-town comparison with price movement over that period.
