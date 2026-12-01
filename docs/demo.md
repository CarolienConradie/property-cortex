# The public demo

A static build of this application, with its data exported ahead of time, so the
project can be looked at from a link without a server, an account, or anything
that costs money to keep running.

| | |
|---|---|
| **Build** | `npm run build:demo` in `frontend/`, into `frontend/dist-demo/` |
| **Data** | `scripts/build_demo_export.py` → `frontend/public/demo/` |
| **Host** | Firebase Hosting, Spark plan (free, no payment method, its own project) |
| **Writes** | None. There is no backend in the deployment. |
| **Accounts** | None, and none reachable. The application is invite-only. |

## Why it is static

The alternative is a running backend, which means a server that must stay alive,
a database with a copy of real data in it, and a deployment one environment
variable away from the real one. A static bundle has none of those. It also has
a guarantee the running version cannot offer: there is nothing to write to.

That guarantee rests on a property of the source rather than on a permission
check. `apiUrl` in `src/lib/utils.ts` builds the relative path `/api/v1${path}`,
and no `VITE_` variable in this repository names an origin, so there is no
setting that could point the demo at a database. `tests/test_demo_bundle.py`
asserts both.

## What a reviewer sees

1. A permanent banner saying the demo is read-only, that nothing is saved, and
   that no account can be created or reached.
2. The dashboard: 22,824 addresses across three districts, R² **0.679** on
   unseen neighbourhoods against **0.839** if the data is split carelessly, and
   a 26% median error.
3. Twelve worked valuations against the prices actually paid, each with its
   calibrated 80% interval. Eleven of the twelve intervals contain the recorded
   price, which is about what a calibrated 80% interval should do.
4. The evaluation page: one model, one feature set, four splits.
5. The map: 24,180 real sales and 35,698 OpenStreetMap amenities, filtered in
   the browser by DuckDB-WASM over Parquet.

## What is in the bundle

Everything is derived from real data. Nothing is synthesised.

| File | Rows | From |
|---|---|---|
| `sales.parquet` | 24,180 | `data/demo/price_paid_demo.csv.gz`, via the demo database |
| `amenities.parquet` | 35,698 | `data/raw/osm/*.amenities.ndjson`, clipped to the three districts |
| `evaluation.json` | — | `data/models/evaluation_report_GB.json`, unmodified |
| `valuations.json` | 12 | the fitted serving model's own `explain()` |
| `map_coverage.json` | 3 | concave hulls, same SQL as `build_coverage_summary.py` |
| `coverage.json` | 3 | derived from the demo database |
| `manifest.json` | — | provenance, licences and every caveat below |

The two Parquet files are **not committed** — 991 KB and 832 KB against
pre-commit's 500 KB limit, and raising that limit to fit them would be tuning
the guard to pass the commit it exists to catch, which is the argument
`docs/datasets/demo-extract.md` already makes about the extract. The JSON *is*
committed, so the evaluation, the worked valuations and the manifest can be read
in a diff without running anything.

## Building it

Needs Docker (for PostGIS) and the local OSM amenity files.

```bash
docker compose up -d postgres
PYTHONPATH=src/backend python scripts/build_demo_export.py
cd frontend && npm run build:demo
```

Roughly four minutes, most of it the per-H3-cell amenity build. The script
creates a throwaway `property_cortex_demo`, exports from it, and drops it. It
refuses any database whose name does not end in `_demo`.

**It is not reproducible from a clean checkout.** `data/raw/osm/england-latest.osm.amenities.ndjson`
is 84 MB and not committed, so the bundle is built on a machine that has it,
not in CI. CI builds the *frontend* demo bundle and checks it carries no auth
client; it does not rebuild the data.

That split runs through the tests too. The committed JSON is asserted
everywhere, CI included; the three assertions that read the Parquet — both
files present, and the sales table carrying no personal columns — skip where it
is absent, and say so rather than passing quietly. The first version of this
file gated them on `manifest.json`, which *is* committed, so they passed
locally where every file exists and failed in CI where half of them do not.
`test_each_bundle_file_is_committed_or_ignored_as_this_file_says` now checks
the two lists against what git actually tracks, so the split cannot drift from
what this page claims again.

## Deploying it

Its own Firebase project, not a site inside an existing one — the same
separation `TinyWins Public Demo` already uses. A demo that shares a project
shares a billing and IAM boundary with something that is not a demo.

```bash
firebase projects:create property-cortex-demo
firebase hosting:sites:create property-cortex-demo
firebase deploy --only hosting:demo
```

`firebase login` authenticates interactively in a browser, so there is no
token to store and no secret in CI. `.firebaserc` maps the `demo` target to
the site; `firebase.json` points it at `frontend/dist-demo`.

## What it costs to keep alive

Nothing, and it cannot start costing anything: the Spark plan takes **no
payment method**, and a project that exhausts a quota stops serving until the
quota resets rather than generating a bill. Blaze — the plan that does take a
card — is not involved.

Spark gives Hosting **10 GB stored and 360 MB of data transfer per day**. The
daily figure is the binding one. Measured against the built bundle:

| | Over the wire | Visits a day before the cap |
|---|---|---|
| Dashboard, evaluation, valuations | 0.95 MB | ~380 |
| Everything, including the map's two Parquet files | 2.81 MB | ~128 |

Text is counted gzipped, Parquet raw — it is already zstd-compressed, so gzip
buys nothing on it. `tests/test_demo_bundle.py` asserts a cold visit stays
inside the budget for 100 visits a day, which is the test that would have
caught self-hosting DuckDB-WASM: its 33 MB would have been a tenth of the
daily allowance in one page load. Loading the engine from jsDelivr keeps it
off this quota entirely. `firebase.json` carries `X-Robots-Tag: noindex` and the
single-page rewrite — `/map` and `/model-evaluation` have no file behind them,
and without the rewrite every link into the demo except the root would 404.

The headers used to live in `frontend/public/_headers`, which is Cloudflare's
and Netlify's convention. Firebase ignores that file and would have published
it as a static asset: a file stating headers that nobody obeyed.

## What is read-only, and how that is tested

`frontend/src/demo/adapter.test.ts` attempts all thirteen mutating endpoints —
both bare and `/api/v1`-prefixed — and asserts each is refused with 405, plus
the two authenticated reads, refused with 403. Thirty-six assertions.

The refusal is belt and braces. The real guarantee is that the demo bundle
contains no code that can call those endpoints at all: `lib/api.ts` is imported
dynamically behind the `DEMO` flag, so Rollup drops it. CI verifies this by
grepping `dist-demo/` for each auth path **and requiring the real `dist/` to
contain it** — a grep that passes because it was pointed at the wrong directory
proves nothing.

Registration is closed separately, server-side, in the real application:
`REGISTRATION_ALLOWLIST` is empty by default and `POST /api/v1/auth/register`
answers 403 to anyone not named in it. That is not a demo concern — the endpoint
had no gate at all — and `tests/test_registration_is_invite_only.py` covers it.

## What the demo cannot show, and does not fake

| Hidden | Why |
|---|---|
| `/admin` | Pipeline triggers, data-source health, logs. Needs a live orchestrator. |
| `/ml` | Training runs. |
| `/api-keys` | Key minting. Must never appear in a demo. |
| `/login`, `/register` | No accounts. The routes are not registered in the demo build. |
| `/recommend` | Ranks national stock; across three districts it would be a thin version of the best feature. |
| `/docs` | Eleven of its twelve links point into the repository, which is private. A page of 404s is worse than no page. |
| The assistant | Needs an LLM and a RAG index, both server-side. |

## Caveats the demo states on its own pages

- **Three districts, not sixteen.** The map holds 24,180 sales; the evaluation
  beside it is the published run over 2,000,006 across sixteen districts. The
  two scales sit on the same screen and are labelled separately.
- **All three demo districts are inside the model's training set.** Blackpool,
  York and Cornwall are 3 of the 16. Every valuation shown is therefore the
  spatial-block case (R² 0.679), never the cross-district one (0.175, 35%
  median error). The worked-valuations panel says so.
- **Three features are substituted.** `dist_coast_m`, `elevation_m` and
  `terrain_roughness_m` need a DEM this machine does not have, so the model uses
  the medians it was fitted on; the four building-footprint features are absent
  entirely. The other sixteen, including all thirteen amenity features, are
  measured from real OpenStreetMap geography through the project's own
  `property_amenity_features` view. `manifest.json` records which is which, per
  feature.
- **2000–2025.** 1995–1999 were left out to keep the extract small, and 2026 is
  still filling up.

## Attribution

Contains HM Land Registry data © Crown copyright and database right 2026, and
ONS Postcode Directory data, both licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
Amenities © OpenStreetMap contributors, ODbL 1.0. Basemap tiles from
OpenFreeMap. The attribution is rendered on every page by
`components/layout/DataAttribution.tsx` and carried in `manifest.json`.
