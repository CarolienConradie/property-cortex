# Demo extract — `data/demo/price_paid_demo.csv.gz`

The only dataset in this project that is **committed to the repository** rather than
ingested. It exists so that the central claim — that a property model's apparent
accuracy depends mostly on how the data is divided — can be checked by someone who
has not downloaded 5.5 GB of national data and waited out a multi-hour ingest.

| | |
|---|---|
| **Source** | HM Land Registry Price Paid, plus ONS Postcode Directory centroids |
| **Licence** | Open Government Licence v3.0 (both), which permits redistribution with attribution |
| **Records** | 24,180 sales at 22,824 addresses |
| **Districts** | Blackpool, York, Cornwall |
| **Period** | 2000–2025 |
| **Size** | 464 KB gzipped |
| **Built by** | [`scripts/build_demo_fixture.py`](../../scripts/build_demo_fixture.py) |
| **Used by** | [`scripts/run_demo.py`](../../scripts/run_demo.py) — `make demo` |

## What is in it

Every row is a genuine recorded transfer. The postcode, date, price, build form,
tenure and new-build flag are as HM Land Registry published them; the coordinates are
the ONS postcode centroid for that postcode, which is the same geocoding the full
pipeline uses and is why `location_accuracy` is `postcode_centroid` throughout.

```
address_id,district,postcode,latitude,longitude,sale_date,price,property_type,build_form,tenure,new_build
```

`address_id` is a dense integer assigned per file, not a Land Registry identifier. The
real address key is an md5 of postcode + PAON + SAON, and shipping those hashes would
cost more space than the rest of the file and compress badly. The integer carries the
same grouping, so thirty years of sales at one dwelling collapse to one property
exactly as they do in the full database.

## Why it is not a slice of the raw national CSV

That would have been simpler and it is not possible honestly. The raw file identifies
an address by postcode plus PAON (house number or name) and SAON (flat or unit); this
database keeps only the postcode and the hashed key. Emitting raw-format rows would
mean inventing house numbers, or putting opaque tokens in columns labelled `street`.
The extract names its own columns instead, and `run_demo.py` loads it.

The consequence is that `make demo` does not exercise
[`scripts/load_price_paid_bulk.py`](../../scripts/load_price_paid_bulk.py). It does
exercise the migrations, `load_evaluation_frame`, and the evaluation harness itself —
the parts the published numbers come from.

## How it is sampled

Stratified by district and year: the most recent 310 sales per district per year, by a
salted hash of the sale id, so every temporal fold has rows in every district rather
than whichever years fell out of a flat sample. The sample size is chosen to stay
under pre-commit's 500 KB large-file limit — raising that limit to ship more sample
data would be tuning a guard to fit the commit it is meant to catch.

## What it cannot show

- **Not the published figures.** Three districts against sixteen, 24,180 sales against
  2,000,006. The absolute scores are lower and are not comparable.
- **No amenity, environment or building features**, which the
  [model card's ablation](../ml/model-card.md#features) puts at roughly 0.3 of
  spatial-block R². The demo model has build form, tenure, new-build status, property
  type, district, sale year and the neighbourhood price encoder, and nothing else.
- **Cross-district runs three folds**, not sixteen, so that row is noisier than the
  published one.
- **1995–1999 are absent**, to keep the file small.
- **2026 is absent** because it is still filling up — Price Paid registers a sale weeks
  to months after it completes.

## Rebuilding it

Needs the full database:

```bash
PYTHONPATH=src/backend python scripts/build_demo_fixture.py
```

The sampling is deterministic given the same salt and database, so rebuilding on
unchanged data reproduces the committed file.

## Attribution

Contains HM Land Registry data © Crown copyright and database right 2026, licensed
under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
Contains OS data © Crown copyright and database right 2026; contains Royal Mail data ©
Royal Mail copyright and database right 2026; source: Office for National Statistics
licensed under the Open Government Licence v3.0.
