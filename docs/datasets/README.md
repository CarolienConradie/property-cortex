# Datasets

One page per source: where it comes from, what it licenses, how often it changes,
and what is wrong with it.

## South Africa — municipal valuations

| Dataset | Status | Records | Page |
|---|---|---|---|
| Mossel Bay valuation roll | Live | 41,572 | [mosselbay-valuation-roll.md](mosselbay-valuation-roll.md) |
| Hessequa valuation roll | Live | 19,875 | [hessequa-valuation-roll.md](hessequa-valuation-roll.md) |
| Oudtshoorn valuation roll | **Loaded; source emptied Aug 2026** — cannot currently be re-ingested | 17,843 | [oudtshoorn-valuation-roll.md](oudtshoorn-valuation-roll.md) |
| Theewaterskloof valuation roll | Live | 17,105 | [theewaterskloof-valuation-roll.md](theewaterskloof-valuation-roll.md) |
| Cape Town / George valuation rolls | **Unavailable** | — | [unavailable-sources.md](unavailable-sources.md) |

**96,395 properties, all from published municipal rolls.**

## England and Wales — recorded sale prices

| Dataset | Status | Records | Page |
|---|---|---|---|
| HM Land Registry Price Paid | Live | **29,604,634 sales** at 15,701,348 addresses | [uk-land-registry-price-paid.md](uk-land-registry-price-paid.md) |
| ONS Postcode Directory | Live | 2,723,596 postcodes | geocoding source, `scripts/load_onspd.py` |
| Properties **for sale** | **Not ingested — no free licensed feed exists** | 0 | [uk-for-sale-listings.md](uk-for-sale-listings.md) |
| EPC (floor area, energy rating) | **Pipeline written, not yet ingesting** | 0 | — |
| Demo extract (committed) | Live | 24,180 sales at 22,824 addresses | [demo-extract.md](demo-extract.md) |

Price Paid covers **England and Wales only**. Scotland is Registers of Scotland
and Northern Ireland is Land & Property Services — separate registries, neither
free. The map dims those two rather than implying they will fill in later.

## Both countries — context layers

| Dataset | Covers | Records | Notes |
|---|---|---|---|
| OpenStreetMap amenities | ZA + GB | 552,631 | Fourteen categories. Geofabrik extracts nationally (`import_osm_pbf.py`); Overpass bounding boxes for single towns — Overpass will not serve a country. |
| Open-Meteo elevation | ZA + GB | 6,755 cells | Elevation and terrain roughness, free, no key |
| Google Open Buildings v3 | ZA | 370,683 footprints; outlines for 78,546 parcels | Building footprints for the four roll municipalities (not Oudtshoorn's parcels — no outlines). [open-buildings.md](open-buildings.md) |

## The two value columns are not the same quantity

A South African row is a **municipal valuation** — a mass-appraisal estimate
produced for rating, on one roll date. A UK row is a **sale price** — what one
buyer paid one seller on one day.

They must not be mixed into one median, one table, or one accuracy score, and the
application never does: every query is scoped by country, and the frontend carries
the distinction explicitly in `useCountryStore`. A model evaluated on one says
nothing about the other, which is why the app shows *"no model has been evaluated
for the United Kingdom"* rather than borrowing South Africa's R².

## Provenance rule

Every valuation carries a `source` string. Only rows whose source begins
`valuation_roll_` (ZA) or `land_registry` (GB) are eligible for model training;
the filter lives in `ml/evaluation/harness.py` as `COUNTRY_SOURCES`. Synthetic
rows cannot be trained on by accident — see
[synthetic-seed-data.md](synthetic-seed-data.md), which is
**purged from this database** and asserted so by
`scripts/purge_synthetic_data.py`.

## Personal data

Municipal valuation services commonly publish owner names, and some publish
account arrears and metered consumption. **None of it is requested.** The ingest
pipeline uses an explicit field allowlist per municipality, backed by a denylist
assertion (`DENIED_FIELD_TOKENS`) that raises if a future edit introduces a
matching column. The guard is covered by tests that walk every configured
allowlist.

Price Paid contains no personal data — HM Land Registry removes it before
publication — but it does carry a house-level address. Addresses are hashed into
an opaque `_address_key()` for deduplication rather than stored as an identifier.
