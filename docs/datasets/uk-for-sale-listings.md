# UK properties for sale — why there is no feed here

| | |
|---|---|
| **Status** | **Not ingested.** No source connected. |
| **Records** | 0 |

Every property figure in this project is something that has **already sold** (UK)
or a **municipal rating estimate** (South Africa). Neither is a list of homes you
can go and buy today, and the application says so on the page rather than letting
the interface imply otherwise.

This page exists because "why doesn't it show properties for sale?" is the first
question anyone sensible asks, and the answer is a licensing constraint rather
than an oversight.

## What was surveyed

| Source | Free? | Verdict |
|---|---|---|
| Rightmove | No public API | Terms forbid scraping. Datafeeds are for member agents only. |
| Zoopla | API closed | Closed to new partners since 2021. |
| OnTheMarket | No public API | Same position as Rightmove. |
| PropertyData | Paid | Subscription, priced on application, no free tier. |
| Street Data / Sprift / Searchland | Paid | Commercial agreements. |
| [Homedata](https://homedata.co.uk/developers) | **Free tier** | 100 requests/month, live-listings endpoint, licensed aggregation of HMLR / MHCLG / OS / Environment Agency / Home.co.uk. The only free licensed option found. |

**There is no Open Government Licence equivalent for on-sale listings.** Price
Paid, EPC, OS Open Data and the Environment Agency flood layers are all free and
openly licensed precisely because they are public records. What a house is
currently advertised at is a commercial dataset owned by portals, and it is not
published openly by anyone.

## Why the project does not scrape

Two scrapers used to exist here for the South African portals (Rawson,
PrivateProperty). **They were deleted**, unrun, along with their orchestrator
registrations.

The reason is not squeamishness. Portal terms of service prohibit automated
extraction; a scraper is a licensing liability that breaks whenever the target
changes its markup, and a data pipeline whose legality depends on nobody looking
is not a pipeline anyone should put their name on. Removing them cost the project
nothing real — the table they filled was empty.

## What was built instead

An **appraisal engine** (`ml/appraisal.py`, `POST /recommender/appraise`). The
buyer finds a listing wherever they like — a portal, an agent's window, a
licensed feed later — and supplies its postcode, type and asking price. The
engine answers the question that actually matters:

> Is that a fair price for this kind of property, in this exact place?

It does this from real recorded sales:

1. **Comparables** at the same postcode and property type, widening to the
   postcode sector then the district only when the tighter set holds fewer than
   six sales. The response always states which level it settled on.
2. **Age adjustment** — comparables are restated in today's money using the
   district's own repeat-sales growth rate, because a 2021 sale is not evidence
   about 2026 prices.
3. **An interval and a count**, not a single number. Sixteen comparables spanning
   £286k–£430k is a different statement from two at £310k.
4. **An explicit extrapolation warning.** Price Paid is published with a lag, so
   part of the age adjustment runs past the last observed sale. The response
   reports how many years of it rest on the growth rate continuing rather than on
   anything measured.

This is strictly better than a scraped listings table would have been: it works
for any property in the sixteen loaded districts, it carries no licensing risk,
and it makes the comparison — asking price against *sold* evidence — that a
listings table alone could not.

## Connecting a licensed feed later

`ForSaleListing` (`db/models/property.py`, table `for_sale_listings`) is still in
the schema and still empty. It already carries price, bedrooms, bathrooms, floor
area, coordinates, source and `is_active`, so a licensed provider can be mapped
into it without a migration.

Before doing that, check the provider's terms on **storing and redisplaying**
listings. Homedata's terms prohibit redistributing their data without
authorisation, and a publicly reachable portfolio app showing their listings may
count. Ask them in writing first.

## Known limitation of the appraisal

Price Paid records no floor area, bedroom count, condition or lease length. Two
properties at the same postcode with the same build form can differ by a factor of
three for reasons the data cannot see. The UK valuation model's honest median error is
26%, and the engine does not pretend to price a specific building — see the
[model card](../ml/model-card.md).

The EPC pipeline is intended to close part of this gap (floor area and habitable
rooms) and is written but not yet ingesting.
