# Valuation sources that do not work

Recorded so nobody re-investigates them. Verified 2026-08-17.

## City of Cape Town — no public market-value layer

- `web1.capetown.gov.za/web1/gv2025` is an ASP.NET WebForms page, not a queryable
  API. It renders one property at a time behind a postback form.
- `citymaps.capetown.gov.za` exposes land-parcel layers (zoning, area) with **no
  value field**.

A paid or formal data licence from the City is the only realistic route. This is the
single biggest gap in the dataset — Cape Town would add hundreds of thousands of
properties and a genuine metropolitan housing market.

## George — service withdrawn

The codebase previously targeted
`gis.george.gov.za/server/rest/services/CONSOLIDATED_VALUATION_ROLL/FeatureServer/0`.
That service now returns:

```
{"error":{"code":500,"message":"Service CONSOLIDATED_VALUATION_ROLL/MapServer not started"}}
```

Enumerating the full George catalogue shows **no valuation service remains**. The
closest survivor, `Property_Printing_Labels/MapServer/1` ("Registered Properties"),
is cadastre only — SG codes, erf numbers and area, with no value column.

## How the working sources were found

Not by guessing municipal hostnames, which is how the two dead ends above were
found. By querying the ArcGIS Online catalogue directly:

```
https://www.arcgis.com/sharing/rest/search?q=valuation+roll+South+Africa&f=json
```

This returns items regardless of which municipality hosts them, and is how both
Oudtshoorn and Theewaterskloof surfaced. Worth repeating periodically — more
municipalities publish over time, and each new one is a `MUNICIPALITIES` entry with
no new code.

Repeating that search later found **Mossel Bay** (41,572 valuations), now the
largest source in the project. Candidates still worth re-checking:

- **Hessequa** (`hessequa_admin`) publishes a "Valuation Roll" table with
  `Market_Value` and 21,525 rows, but **no geometry** — it would need a cadastral
  layer to join against, and none is published alongside it.
- **Drakenstein** (`Drakgis`) publishes only a *supplementary* valuation layer of
  491 points, too small to matter and carrying valuer comments.
- **Knysna** (`KnysnaGIS`) publishes a rich property viewer, but its valuation
  layers expose no market-value column.
- Stellenbosch, Overstrand and Saldanha Bay: no valuation service found.
