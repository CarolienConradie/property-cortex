# Hessequa valuation roll

| | |
|---|---|
| **Publisher** | Hessequa Municipality, "HLM_Property_Valuation" |
| **Endpoint** | `https://services2.arcgis.com/jKsK39SSOMoVrJ6W/arcgis/rest/services/HLM_Property_Valuation/FeatureServer/0` |
| **Format** | ArcGIS FeatureServer, polygon layer (values and geometry share one layer) |
| **Licence** | Public municipal data. No explicit licence published; used here for research. |
| **Refresh** | Roll-based, not a live feed |
| **Roll year** | 2022 |
| **Records** | **19,875 load after cleaning** (`MarketValue>0` server-side filter) |
| **Pipeline** | `orchestrator.run("valuation_roll_hessequa")` |

The Garden Route coast between Mossel Bay and Swellendam — Stilbaai, Riversdale,
Witsand, Albertinia. Median value R483,000, which places it between Mossel Bay's
R885,000 and Oudtshoorn's R305,000.

## Fields requested

`SG_Code`, `MarketValue`, `Size`, `Prop_Category`, `Physical_Addr`, `Township`,
`Stand_No`, `DATE_STAMP`, plus server-computed centroid in EPSG:4326.

No owner column is requested. The `DENIED_FIELD_TOKENS` assertion covers this
allowlist as it does the others.

## Coded categories

Hessequa is the one roll that publishes **category codes rather than category
names** — `RESIMP`, `FARAGR`, `RESVAC`, `BUSIMP`, `MUNVAC` and so on, 18 distinct
values. Read literally, `RESIMP` (12,660 parcels, residential improved) and
`FARAGR` (2,794, farm agricultural) would be two unrelated strings with nothing
in common with Mossel Bay's spelled-out `Residential`.

`CATEGORY_CODE_PREFIXES` in `valuation_roll.py` maps the leading token —
`RES` → residential, `FAR` → farm, `BUS` → business, `MUN` → municipal,
`PSINFR` → public service infrastructure — so a category means the same thing in
every municipality. Without it the cross-town evaluation would be scoring the
model on a category vocabulary it had never seen, and reading that as poor
geographic generalisation.

## Known problems

- **`DATE_STAMP` is not the roll date.** Values run from 2005 to 2022, which is
  an *edit* timestamp per parcel, not the valuation effective date. The roll year
  is 2022 for every row; the pipeline sets it from config rather than trusting
  this column.
- **Single roll year**, as with all four South African sources, so no temporal
  holdout is possible on this side of the project. Only the UK Price Paid data
  supports one.
- **Value range R200 to R57.3m.** The floor is a nominal figure on municipal or
  servitude land rather than a real market value; the tail is coastal Stilbaai.
