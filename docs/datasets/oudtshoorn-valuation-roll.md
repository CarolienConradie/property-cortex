# Oudtshoorn valuation roll

| | |
|---|---|
| **Publisher** | Oudtshoorn Municipality, via Garden Route GIS (`GardenRouteGIS`) |
| **Endpoint** | `https://services5.arcgis.com/G8Pqo3DzH8fIDN8F/arcgis/rest/services/Oudtshoorn_Valuation_Spatial/FeatureServer/0` |
| **Format** | ArcGIS FeatureServer, polygon layer |
| **Licence** | Public municipal data. No explicit licence published; used here for research with owner data excluded. |
| **Refresh** | Roll-based. Municipal general valuations run on a 4–5 year cycle with supplementary rolls between. Not a live feed. |
| **Roll year** | 2023 |
| **Records** | 33,117 parcels total; 18,605 carry a market value; **17,843 load after cleaning** |
| **Pipeline** | `orchestrator.run("valuation_roll_oudtshoorn")` |
| **Status** | **Source emptied.** Checked 2026-09-14: the layer still exists but holds 0 features (last edited 2026-08-25). The 17,843 rows already loaded are unaffected; a re-ingest today would load nothing. |

## Fields requested

`SG_CODE`, `Market_Value`, `Extent__M2_`, `Category_of_Property`,
`Physical_Address_of_the_Property`, `Township_Name`, `ERF_No`, `DATE_STAMP`,
plus server-computed centroid in EPSG:4326.

**Deliberately not requested**: `Full_Names_of_Owner_s_`.

## Why values and geometry come together

This layer carries both, so no join is needed — unlike Theewaterskloof. Centroids
are requested from the server (`returnCentroid=true`) rather than downloading full
parcel rings.

## Known problems

- **The service no longer serves the roll.** `Oudtshoorn_Valuation_Spatial/FeatureServer/0`
  returns a count of zero. The same publisher's `Oudtshoorn_Valuations` service holds
  22,688 roll rows, but as a table with no geometry — so neither a parcel centroid nor
  an outline can be derived from it — and it carries an owner-name column, which the
  field denylist would refuse to request. Consequences here: Oudtshoorn cannot be
  re-ingested, and it has no parcel outlines, so its properties have no building
  features (see [open-buildings.md](open-buildings.md)). Re-check before assuming
  either is permanent; municipal services are republished without notice.
- **Mixed units in `Extent__M2_`.** Agricultural parcels appear at both 221 m² and
  23,357,213 m². 62 values outside a plausible range are nulled at ingest rather
  than guessed at.
- **Multi-polygon parcels.** One legal property returns one identical row per
  polygon, differing only in centroid. 762 such rows are merged to a single
  property at the mean position, and H3 indices are computed after that merge.
- **44% of parcels have no market value** and are filtered out at the query.
- **`DATE_STAMP` is a processing date**, not a valuation date. Treated as the roll
  date for want of anything better; the roll year is what actually matters.
