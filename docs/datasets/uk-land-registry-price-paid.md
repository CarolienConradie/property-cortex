# HM Land Registry Price Paid

| | |
|---|---|
| **Publisher** | HM Land Registry |
| **Endpoint** | `http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-complete.csv` |
| **Format** | Single CSV, ~4.5 GB, one row per transfer, 1995 to present |
| **Licence** | Open Government Licence v3.0. Attribution required; see below. |
| **Refresh** | Monthly |
| **Coverage here** | 16 English districts (see below) |
| **Records** | 2,437,671 sales in scope |
| **Pipeline** | `orchestrator.run("land_registry")` |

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

## Districts loaded

Chosen for spread across price level and geography rather than completeness —
the point is that the model meets genuinely different markets, not that it covers
England.

| | |
|---|---|
| Coastal / resort | Brighton and Hove; Bournemouth, Christchurch and Poole; Cornwall; Blackpool |
| Northern cities | Leeds; Sheffield; Liverpool; Bradford; City of Kingston upon Hull |
| Midlands | Birmingham |
| Historic / tourism | York |
| Large rural unitaries | North Yorkshire; County Durham; Somerset; Wiltshire |
| Commuter belt | Buckinghamshire |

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

Only Category A (standard price paid) transfers are kept. Category B covers
repossessions, buy-to-lets and transfers not at full market value, which would
bias the target downwards.

## Geocoding

Price Paid ships a postcode, not a coordinate. Postcodes are resolved in bulk
through **postcodes.io** (Open Government Licence, no key, 100 per request),
which yields a postcode-centroid position — typically accurate to a street or a
short terrace, not to a building. Every property geocoded this way is stamped
`location_accuracy = 'postcode_centroid'` so it can be told apart from South
Africa's parcel-polygon centroids, which are genuinely per-property.

This matters for the amenity features: a distance-to-school computed from a
postcode centroid is a distance for the whole postcode. It is the reason the
amenity build runs per H3 cell for the UK and per property for South Africa.

## One address, many sales

`_address_key()` hashes `postcode | paon | saon`, so thirty years of transfers on
the same dwelling accumulate against **one** property row rather than creating
thirty. 2,437,671 sales therefore resolve to far fewer properties — and the
addresses that sold more than once, at least twelve months apart, are exactly the
repeat-sales pairs the growth index is built from.

## Known problems

- **Nominal prices across thirty years.** A 1996 sale and a 2024 sale are not the
  same quantity either. Without a time feature the model was beaten by a
  cell-median baseline under spatial CV; `sale_year` is now a model feature for
  this reason.
- **No property attributes.** Price Paid carries no floor area, bedroom count, or
  condition — only a four-way property type (detached/semi/terraced/flat). This
  is what the EPC pipeline is meant to fill, and until it lands the UK model is
  working with markedly less about the building than a valuation roll gives.
- **Postcode centroids, not buildings**, as above.
- **New-build postcodes may be missing** from postcodes.io if they were issued
  after its last ONS refresh; those sales load without coordinates and are
  excluded from any spatial feature.

## Attribution

> Contains HM Land Registry data © Crown copyright and database right 2024. This
> data is licensed under the Open Government Licence v3.0.
