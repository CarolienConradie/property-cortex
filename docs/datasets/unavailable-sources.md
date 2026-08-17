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

Candidates worth re-checking: Knysna (`KnysnaGIS` publishes a public viewer),
Drakenstein, Stellenbosch, Overstrand, Mossel Bay, Saldanha Bay.
