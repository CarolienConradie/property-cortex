# Datasets

One page per source: where it comes from, what it licenses, how often it changes,
and what is wrong with it.

## South Africa — municipal valuations

| Dataset | Status | Records | Page |
|---|---|---|---|
| Mossel Bay valuation roll | Live | 41,572 | [mosselbay-valuation-roll.md](mosselbay-valuation-roll.md) |
| Hessequa valuation roll | Live | 19,875 | [hessequa-valuation-roll.md](hessequa-valuation-roll.md) |
| Oudtshoorn valuation roll | Live | 17,843 | [oudtshoorn-valuation-roll.md](oudtshoorn-valuation-roll.md) |
| Theewaterskloof valuation roll | Live | 17,105 | [theewaterskloof-valuation-roll.md](theewaterskloof-valuation-roll.md) |
| Cape Town / George valuation rolls | **Unavailable** | — | [unavailable-sources.md](unavailable-sources.md) |

**96,395 properties, all from published municipal rolls.**

## United Kingdom — recorded sale prices

| Dataset | Status | Records | Page |
|---|---|---|---|
| HM Land Registry Price Paid | Live | 2,437,671 sales | [uk-land-registry-price-paid.md](uk-land-registry-price-paid.md) |
| EPC (floor area, energy rating) | **Pipeline written, not yet ingesting** | 0 | — |

## Both countries — context layers

| Dataset | Covers | Notes |
|---|---|---|
| OpenStreetMap amenities (Overpass) | ZA + GB | Schools, hospitals, retail, transport, parks, coastline |
| Open-Meteo elevation | ZA + GB | Elevation and terrain roughness, free, no key |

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
