# HM Land Registry Price Paid

| | |
|---|---|
| **Publisher** | HM Land Registry |
| **Endpoint** | `http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-complete.csv` |
| **Format** | Single CSV, ~4.5 GB, one row per transfer, 1995 to present |
| **Licence** | Open Government Licence v3.0. Attribution required; see below. |
| **Refresh** | Monthly |
| **Coverage here** | **All of England and Wales** — 467 districts |
| **Records** | **29,604,634 sales** at 15,701,348 addresses, 1995-01-01 to 2026-06-30 |
| **Pipeline** | `scripts/load_price_paid_bulk.py` (national) · `orchestrator.run("land_registry")` (district subset) |

This is the reason the project has a second country. Price Paid is the thing the
South African rolls are not: **an actual transaction price**, recorded at the
point of sale, with a date attached, going back thirty years. That difference
drives everything downstream — repeat-sales growth, a temporal holdout, and a
target the model can be honest about — and it is why the two countries are never
mixed into one table or one accuracy score.

## The value is a different quantity

A South African row is a **municipal valuation**: a mass-appraisal estimate
produced for rating, on one roll date, by the municipality. A UK row is a **sale
price**: what one buyer paid one seller on one day. They are not comparable, and
averaging them would be meaningless. The frontend carries this distinction in
`useCountryStore` (`valueLabel`, `valueNote`) rather than leaving it to a caption.

## Coverage: England and Wales, not the UK

**Price Paid covers England and Wales only.** Scotland is Registers of Scotland
and Northern Ireland is Land & Property Services — separate registries, neither
free. No amount of work on this source will fill Scotland in, which is why the
map draws England and Wales solid and dims the other two rather than leaving the
reader to infer the gap from an absence of dots.

467 districts appear in the data. That is more than the ~330 current local
authorities because Price Paid preserves the district recorded at the time of
sale, and thirty years of boundary reform leaves historic districts in the file
alongside the unitaries that replaced them. The largest by transaction count:

| District | Sales |
|---|---:|
| Birmingham | 423,560 |
| Leeds | 391,000 |
| Bradford | 256,267 |
| Sheffield | 238,885 |
| City of Bristol | 231,651 |
| Manchester | 225,978 |

### The earlier sixteen

Before the national load this held sixteen districts chosen for spread across
price and geography — Brighton and Blackpool deliberately at opposite ends of the
price range, so distance-to-coast could not trivially work the way it does in the
Western Cape. That selection is still the default for a fast local run
(`--history` without `--all-districts`); the reasoning is preserved in
`DISTRICTS` in `land_registry.py`.

### District is not county

The pipeline filters Price Paid's **DISTRICT** column (index 12), not its
**COUNTY** column (index 13). The two are easy to confuse and the failure is
silent: "Greater London", "Kent" and "West Yorkshire" are counties, appear
nowhere in the district column, and a filter naming them matches zero rows
without raising anything. This cost a full reload once. `land_registry.py`
carries the same warning at the point of the mistake.

## Fields used

`transfer_date`, `price_paid`, `postcode`, `property_type`, `old_new`,
`duration`, `paon`, `saon`, `street`, `locality`, `town_city`, `district`.

`property_type`, `duration` and `old_new` are stored per sale in
`price_paid_attributes` as build form (detached, semi-detached, terraced, flat),
tenure (freehold, leasehold) and new-build status. Until September 2026 the loader
read them and kept none — detached, semi-detached and terraced were collapsed into
one "house" — so they were recovered by re-staging the source file and matching
each record to its sale on address key, date and price
(`scripts/backfill_price_paid_attributes.py`): 29,601,787 of 29,604,634 sales
(99.99%) matched. The unmatched 2,847 are records Land Registry has corrected since
the national load.

Only Category A (standard price paid) transfers are kept. Category B covers
repossessions, buy-to-lets and transfers not at full market value, which would
bias the target downwards.

## Geocoding

Price Paid ships a postcode, not a coordinate.

This was originally done by calling **postcodes.io** in batches of 100. That is
the right tool for sixteen districts — it resolved 156,769 postcodes in about
forty minutes — and it does not survive contact with a country: England and Wales
hold ~2.4m live postcodes, which is roughly 24,000 HTTP round trips against a
free service nobody is paying to hammer.

Geocoding now joins a local copy of the **ONS Postcode Directory** (the same
underlying Code-Point Open data, Open Government Licence, one 246MB file). All
2,723,596 UK postcodes load in under a minute, and geocoding becomes an indexed
join instead of an API call. See `scripts/load_onspd.py`.

Either way the result is a postcode-centroid position — accurate to a street or a
short terrace, not to a building. Every property geocoded this way is stamped
`location_accuracy = 'postcode_centroid'` so it can be told apart from South
Africa's parcel-polygon centroids, which are genuinely per-property.

This matters for the amenity features: a distance-to-school computed from a
postcode centroid is a distance for the whole postcode. It is the reason the
amenity build runs per H3 cell for the UK and per property for South Africa.

## One address, many sales

An address is keyed on `postcode | paon | saon`, so thirty years of transfers on
the same dwelling accumulate against **one** property row rather than creating
thirty. 29,604,634 sales resolve to 15,701,348 addresses — an average of 1.9
sales each — and the addresses that sold more than once, at least twelve months
apart, are exactly the repeat-sales pairs the growth index is built from.

The national loader hashes with md5 rather than sha1, because Postgres ships
md5() in core and pgcrypto is not installed here; it is a deduplication key, not
a security primitive. The two loaders therefore produce different keys, which is
why the bulk path clears prior rows rather than silently duplicating every
address.

## Loading 29.6 million rows

The ORM pipeline reads the CSV into a list of dicts, transforms that into a
second list and a DataFrame, then loops row by row — and to deduplicate it pulls
every existing property into a dict and every existing sale into a set. That is a
reasonable shape for a few hundred thousand sales and structurally impossible for
England and Wales: roughly 15GB of Python dicts before the DataFrame exists, plus
one round trip per row. It died holding 2.9GB, three million sales in.

`scripts/load_price_paid_bulk.py` gives the work to the database instead — COPY
into an unlogged staging table, derive the address key, coordinates and H3 cells
in SQL, then `INSERT ... SELECT`. Resident memory during the national load stayed
at **0.04GB, flat**, because no row is ever held in Python.

It is not fast: the full load took **25 hours**, nearly all of it in the single
`INSERT ... SELECT` of 29.6m sales joined back to `properties`. It is, however,
the only shape that finishes at all.

## Known problems

- **Nominal prices across thirty years.** A 1996 sale and a 2024 sale are not the
  same quantity either. Without a time feature the model was beaten by a
  cell-median baseline under spatial CV; `sale_year` is now a model feature for
  this reason.
- **Few property attributes.** Price Paid carries no floor area, bedroom count, or
  condition — only build form, tenure and new-build status, which the model now
  uses. Floor area is what the EPC pipeline is meant to fill.
- **Postcode centroids, not buildings**, as above.
- **New-build postcodes may be missing** from postcodes.io if they were issued
  after its last ONS refresh; those sales load without coordinates and are
  excluded from any spatial feature.

## Attribution

> Contains HM Land Registry data © Crown copyright and database right 2026. This
> data is licensed under the Open Government Licence v3.0.

The app shows this under every page (`frontend/src/components/layout/DataAttribution.tsx`).
