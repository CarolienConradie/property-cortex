# Property Cortex

### Property Intelligence for England and Wales

[![CI](https://github.com/CarolienConradie/property-cortex/actions/workflows/ci.yml/badge.svg)](https://github.com/CarolienConradie/property-cortex/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB)](https://react.dev/)
[![PostGIS](https://img.shields.io/badge/PostGIS-16-336791)](https://postgis.net/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> Find where to buy, weighted by what *you* care about — and an argument about how
> to evaluate the model underneath it honestly.

---

## Highlights

Every number here is measured, reproducible, and linked to where it comes from.
Several of them are unflattering, which is the point.

**One model, 29,604,634 recorded sales, five ways of scoring it.** R² 0.839 with
leaked neighbourhoods, **0.679** holding out whole neighbourhoods, 0.175 in an
unseen district, 0.731 in a year that had not happened yet. Same model, same
features, same rows — only the split changes.
[↓](#the-question-this-project-answers)

**You can check that in 88 seconds.** `make demo` runs the same harness over a
committed 24,180-sale extract of real HM Land Registry data. No download, no key,
no 5.5 GB file — and 0.178 of R² still evaporates under spatial blocking.
[↓](#check-it-yourself-in-about-two-minutes)

**The prediction intervals carry a proof, and the proof cost 21% of their width.**
Quantile regression claimed 80% coverage and delivered 74%. Conformalised and
calibrated on held-out H3 blocks, they measure **80.2%**. Calibrated the obvious
wrong way — on the model's own training rows — the correction comes out at
−0.0001 and buys nothing. *Where the calibration rows come from is the result.*
[↓](#the-intervals-now-carry-a-guarantee-and-it-cost-21-of-their-width)

**The model has a shelf life.** Held out by year rather than by place, R² barely
moves — but the bias tracks the market: 7–8% low through the 2021–22 surge, zero
through the flat years after. Frozen for seven years it runs **22% low**. Nothing
retrains it on a schedule, and the model card says so.
[↗](docs/ml/model-card.md#holding-out-time)

**The biggest honest gain came from fields the loader was throwing away.** Whether
a home is detached, semi-detached, terraced or a flat, freehold or leasehold, new
build — all recorded by Price Paid, all discarded. Restored, they were worth
**0.092–0.096** of spatial-block R² at each of three seeds.
[↗](docs/ml/model-card.md#features)

**A gradient booster that loses to a one-line baseline is a finding, not an
embarrassment.** The first UK evaluation scored 0.124 against an H3-cell-median
baseline's 0.264. The baseline is still in every report, for exactly that reason.
[↓](#a-model-that-lost-to-a-one-line-baseline)

**Five pages, not ten.** Five were deleted after an audit found them backed by
synthetic or empty tables — one reported average prices of R6.6m–R8.0m against a
real median of R230,000.
[↓](#overview)

398 backend tests across 35 files (391 in CI, which leaves out `test_embeddings.py`)
and 96 frontend tests across 11, CI green on lint, tests, frontend build and a
rendered Helm chart. One of those tests checks that these very numbers are
still true, because they had already gone stale twice.

---

## The question this project answers

**How much of a property model's apparent accuracy is an illusion?**

Property values are spatially autocorrelated: two houses on the same street are
near-duplicates. Random k-fold puts one in training and its neighbour in the test set,
so the model is scored on rows it has effectively already seen.

Below is one model over **29,604,634 real recorded sales** covering all of England and
Wales. The only thing that changes between rows is **how the data is divided**.

**United Kingdom** — HM Land Registry Price Paid, 2,000,006 sales sampled from 2,571,275 in sixteen districts

| Evaluation | R² | Median error | What it means |
|---|---:|---:|---|
| Leaky features + random k-fold | **0.839** | 17% | The careless number again |
| Correct features + random k-fold | **0.836** | 18% | |
| **Correct features + spatial blocks** | **0.679** | **26%** | **Honest, in an unseen neighbourhood** |
| Correct features + cross-district | **0.175** | 35% | Weak, in an unseen district |
| Correct features + temporal | **0.731** | 18% | A year that had not happened yet — see below |

These are five different questions, not a difficulty ranking. The temporal row scores
*better* than spatial blocking because it holds out **when** and keeps **where**: every
test property sits in a neighbourhood the model knows. What goes wrong over time is not
a worse score but a **bias** — the model ran 7–8% low through the 2021–22 price surge
and was unbiased through the flat years that followed. Frozen for seven years it is 22%
low. [The detail](docs/ml/model-card.md#holding-out-time).

The UK model's largest gain came from something Price Paid always recorded and the
loader threw away: whether a home is **detached, semi-detached, terraced or a flat**,
**freehold or leasehold**, and **new build**. Detached, semi-detached and terraced had
been collapsed into one "house". Restored, they raised spatial-block R² by 0.092–0.096
and cut median error by 5.1–5.3 points at each of three seeds, on identical samples —
almost all of it on detached (−9.8 points) and terraced (−9.5) homes, the two ends of
what "house" used to hide. The published figures moved further than that because the
evaluated districts also grew from 931,898 to 2,571,275 sales; on today's data without
the new features the same model scores about 0.58. Both steps are in the
[model card](docs/ml/model-card.md).

**The naive number is well above the honest one** — 0.836 against 0.679. Under random
k-fold, 100% of test neighbourhoods also appear in training; under spatial blocking,
none do. The gap has narrowed as the model learned more about the home itself: build
form and tenure transfer to an unseen neighbourhood, where a memorised street price does
not. The model is also scored against a cell-median baseline, and beating it is not
automatic — see below.

A median error of 26% means **this model may not be used to value an individual
property**. That limitation is stated in the [model card](docs/ml/model-card.md) and
shown in the app itself. Two regression tests guard the gap. One runs in CI, on a
synthetic frame built to reward leakage, and fails if the spatial-block score comes
within 0.2 of the random-split one. The other re-runs the published spatial-block
evaluation on the real data and fails if the score moves more than 0.08 from 0.679 or
comes within 0.1 of the random-split 0.836; it needs the 29.6m-row database, so it is
opt-in (`PROPERTY_CORTEX_REAL_DB=1`) and does not run in CI.

<details>
<summary><strong>South Africa, until September 2026</strong> — the same argument, on
municipal valuation rolls</summary>

The project carried four Western Cape municipalities before it narrowed to the UK. The
code is gone; the data, the migrations and this evaluation are not.

**South Africa** — municipal valuation rolls, 89,837 market-valued properties

| Evaluation | R² | Median error | What it means |
|---|---:|---:|---|
| Leaky features + random k-fold | **0.874** | 18% | The number a careless analysis publishes |
| Correct features + random k-fold | **0.855** | 20% | Still wrong — the split is the larger leak |
| **Correct features + spatial blocks** | **0.497** | **61%** | **Honest: performance in an unseen neighbourhood** |
| Correct features + cross-town | **0.053** | 138% | Near zero, in an unseen town |

The South African model is scored on **market property only**. 6,558 administrative
parcels — municipal, public-service, unregistered and protected land — are left out,
because their roll values are administrative figures (median R1,000–R25,000) rather
than prices. That changes what the table measures, so the cost is published beside it:
kept in, the headline median error reads 70%. And leaving them out is not just a smaller
denominator. Scored on the *same* market properties, the model trained with them does
worse — 68% error against 62%, R² 0.402 against 0.525 — so the exclusion improved the
model, not only the number. Every figure here is in
[`evaluation_report.json`](data/models/evaluation_report.json) under `scope`.

The largest single gain came from **building footprints**. The rolls describe land, not
what stands on it, so a cottage and a mansion on the same size of erf looked identical
and the model squeezed its predictions toward the middle of the market. Google Open
Buildings footprints inside each parcel's outline cut median error by 6–7 points and
raised spatial-block R² by 0.10–0.13 at each of three seeds, most of it at the cheap and
expensive ends. See the [model card](docs/ml/model-card.md) and
[docs/datasets/open-buildings.md](docs/datasets/open-buildings.md).

</details>

### Check it yourself, in about two minutes

Everything above is a claim about numbers you cannot see. So the repository
commits a **24,180-sale extract of real HM Land Registry data** — three districts,
2000–2025, every row a genuine recorded transfer — and runs the same evaluation
harness the published figures come from:

```bash
make db-start && make demo
```

```
Evaluation                                       R²   Median error
------------------------------------------------------------------
Leaky features + random k-fold                0.740           18%
Correct features + random k-fold              0.689           19%
Correct features + spatial blocks             0.510           27%
Correct features + cross-district             0.046           39%
Correct features + temporal                   0.663           20%
------------------------------------------------------------------
  baseline (H3 cell median), random_kfold     0.332           29%
  baseline (H3 cell median), spatial_block    0.122           34%

The illusion: 0.180 of R² evaporates when whole neighbourhoods are held out.
Same model, same features, same rows. Only the split changed.
```

No download, no API key, no 5.5 GB national file. It builds its own database
(`property_cortex_demo`, created and dropped by the script, which refuses to run
against any name not ending `_demo`), migrates it, loads the extract and scores it.

**These are not the published numbers and the script says so.** Three districts
against sixteen, 24,180 sales against 2,000,006, and none of the amenity,
environment or building features — worth roughly 0.3 of spatial-block R² in the
[model card's ablation](docs/ml/model-card.md#features). The absolute scores are
lower and are not comparable. **The gap between the rows is the claim, and the gap
reproduces.** Expect the third decimal to move between runs: LightGBM's threaded
histogram building is not bit-reproducible.

The extract is built by [`scripts/build_demo_fixture.py`](scripts/build_demo_fixture.py)
from the full database, and is redistributable because both sources are Open
Government Licence v3.0 — attributed below and under every page of the app.

### A model that lost to a one-line baseline

The first UK evaluation scored **0.124** under spatial blocking against **0.264** for a
trivial "median price of this H3 cell" baseline. The model was worse than the one-liner.

The cause was that Price Paid spans thirty years of nominal prices and the feature set
contained no notion of *when* a sale happened, so the model was asked to reconcile a
1996 price and a 2024 price for identical houses. Adding `sale_year` moved it to
**0.431** against the baseline's 0.319. With build form and tenure it now scores 0.679
against the baseline's 0.223. The baseline is still kept in every report, for exactly
this reason.

➜ **[Read the analysis](research/02_leakage_and_evaluation.ipynb)** ·
**[Model card](docs/ml/model-card.md)** ·
**[Live evaluation page](#screenshots)** (`/model-evaluation`)

### Why the data is real

The valuation model in this repository was previously trained on properties invented by
`scripts/seed.py` with `random.uniform`. Its synthetic median was **16× the real one**.

It now trains only on published sources — four municipal valuation rolls (Mossel Bay,
Hessequa, Oudtshoorn, Theewaterskloof) ingested from open ArcGIS services, and HM Land
Registry Price Paid — enforced by a provenance filter (`source LIKE 'valuation_roll_%'`
or `'land_registry%'`) so synthetic rows cannot be trained on by accident. Owner names
and account arrears are exposed by the municipal services and are **deliberately never
requested**. See [docs/datasets/](docs/datasets/README.md).

### The two value columns are not the same quantity

South Africa's figure is a **municipal valuation** — a mass-appraisal estimate produced
for rating. The UK's is a **sale price** — what someone actually paid. They are never
mixed into one median, one table, or one accuracy score, and each country carries its
own model and its own evaluation artifact. A country without one shows *"no model has
been evaluated"* rather than borrowing the other's number.

---

## Overview

Property Cortex answers one question: **where should you buy, given what you care
about?** The preference recommender (`/recommend`) scores every property on three
separate components — is it cheap for what it is, does it match your stated preferences,
and has the area appreciated — with the weights in your hands rather than in the model.
Every result comes back with the reason it ranked where it did.

Everything else is what makes that answer trustworthy: real ingested data, a leakage-free
evaluation, an interactive deck.gl map, PostGIS spatial queries, H3 aggregation, and the
OSM amenity pipeline.

The app deliberately ships **five pages, not ten**. Five earlier pages — Market Trends,
For Sale Listings, Suburb Explorer, Compare Suburbs and the Investment Calculator —
were removed because they were backed by synthetic seed data or nothing at all; one of
them reported average prices of R6.6m–R8.0m against a real median of R230,000 — the
project was South African at the time. A page that looks like a feature but is powered
by invented data is worse than no page.

**Data coverage**: all of England and Wales — 29,604,634 recorded sales at 15,701,348
addresses across 467 districts, 1995-2026 — plus 552,631 OpenStreetMap amenities and
elevation. All real.

The project also carried four Western Cape municipalities (96,395 municipal valuations)
until September 2026. That data and every migration behind it are still in the database;
what came out is the code, because a municipal valuation produced for rating and a
recorded sale price are different quantities and maintaining both doubled the surface
area of every feature. The South African evaluation is kept in the model card.

**England and Wales, not the UK.** Scotland is Registers of Scotland and Northern
Ireland is Land & Property Services — separate registries, neither free. The map dims
both rather than implying they will fill in later.

---

## Screenshots

<p align="center">
  <img src="docs/assets/screenshots/dashboard.png" alt="Property Intelligence dashboard — coverage, honest model accuracy, and median error" width="900"/>
  <br/>
  <em>Dashboard — coverage per district and the model&rsquo;s honest accuracy</em>
</p>

<p align="center">
  <img src="docs/assets/screenshots/property-map.png" alt="Interactive map of England and Wales with recorded sales plotted, Scotland and Northern Ireland dimmed" width="900"/>
  <br/>
  <em>Map — deck.gl + MapLibre on OpenFreeMap vector tiles. Scotland and Northern
  Ireland are dimmed: separate registries, neither free.</em>
</p>

> **A note on older screenshots.** Earlier versions of this README showed a
> wildfire-risk map, per-suburb weather and live SARB indicators. An audit found
> the tables behind all three held **zero rows** — they were artifacts of the
> synthetic-seed era. The pages, the API endpoints and the claims have been
> removed rather than left as decoration. What is shown above is what the
> database actually contains.

---

## Features

### Intelligence
- Automated property valuation, evaluated under spatial cross-validation and served
  with its honest metrics and a conformally calibrated prediction interval attached
- Per-property SHAP explanation ("why this valuation")
- **Preference recommender** — rank properties by value, preference fit and area growth, with the weights supplied per request rather than baked into the model
- **Asking-price appraisal** — judge any listing's price against real comparable sales at the same postcode, age-adjusted using the repeat-sales index

### Geospatial
- Interactive map with deck.gl + MapLibre on OpenFreeMap vector tiles — no account, no API key, no card
- PostGIS spatial queries
- H3 hexagonal spatial aggregation
- Amenity distance features (fourteen categories) feeding the model and the recommender
- Environment features — distance to coast, elevation and terrain roughness, from Open-Meteo

### Data
- Municipal valuation roll integration (four municipalities, 96,395 valuations)
- HM Land Registry Price Paid (all of England and Wales, 29,604,634 sales at 15,701,348 addresses)
- OpenStreetMap amenities from Geofabrik extracts (552,631 loaded)
- ONS Postcode Directory for offline geocoding (2,723,596 postcodes)
- Repeat-sales price index, built from 30 years of Price Paid transactions

### Application
- **Find your property** — the preference recommender and the asking-price checker
- Dashboard overview
- Interactive map
- Property search across England and Wales
- **Model evaluation page** — the honest metrics, shown rather than hidden
- Documentation index linking to the model card, datasets and notebooks

---

## Tech Stack

### Frontend
| Technology | Purpose |
|-----------|---------|
| React 19 + TypeScript | UI framework |
| Vite | Build tool |
| Tailwind CSS | Styling |
| shadcn/ui + Radix | Component library |
| TanStack Query | Data fetching |
| Framer Motion | Animations |
| Deck.gl + MapLibre GL | Geospatial visualisation |
| Recharts | Charts |
| Zustand | State management |
| React Router | Routing |

### Backend
| Technology | Purpose |
|-----------|---------|
| FastAPI + Pydantic v2 | REST API |
| SQLAlchemy 2.0 | ORM |
| PostgreSQL 16 + PostGIS | Database |
| DuckDB | Analytics engine |
| Redis | Provisioned (docker-compose, CI) — not yet used by the code |
| Alembic | Migrations |
| GeoAlchemy2 | Spatial ORM |
| H3 | Hexagonal indexing |

### Machine Learning
| Technology | Purpose |
|-----------|---------|
| Scikit-learn | Baseline models |
| XGBoost / LightGBM / CatBoost | Ensemble valuation |
| Optuna | Hyperparameter optimisation |
| SHAP | Model explainability |
| MLflow | Experiment tracking |
| Quantile regression + conformal prediction | Calibrated prediction intervals |

### Infrastructure
| Technology | Purpose |
|-----------|---------|
| Docker + Compose | Containerisation |
| GitHub Actions | CI/CD |
| Ruff | Linting + formatting (`ruff format`) |
| Pytest | Testing |
| Pre-commit | Git hooks |
| Markdown in `docs/` | Documentation |

---

## Architecture

```mermaid
flowchart TB
    subgraph SRC["📥 Data Sources"]
        direction LR
        OSM["OpenStreetMap<br/>amenities"]
        HMLR["HM Land Registry<br/>Price Paid"]
        ROLLS["Municipal<br/>valuation rolls"]
        METEO["Open-Meteo<br/>elevation"]
    end

    subgraph ETL["⚙️ Load — staging table, then SQL"]
        direction LR
        STAGE["COPY into<br/>staging table"] --> SQL["SQL: address key<br/>coordinates · H3"] --> FEAT["Feature and<br/>summary tables"]
    end

    GE{{"Great Expectations<br/>checks after district loads<br/>recorded, not blocking"}}

    subgraph STORE["🗄️ Storage"]
        direction LR
        PG[("PostgreSQL<br/>PostGIS · pgvector · H3")]
        DUCK[("DuckDB<br/>OLAP")]
        REDIS[("Redis<br/>cache")]
        MLF[("MLflow<br/>tracking")]
    end

    subgraph AI["🧠 Intelligence"]
        direction LR
        ML["ML Models<br/>valuation · rental · yield<br/>appreciation · investment · clustering"]
        RAG["RAG Assistant<br/>embeddings · pgvector · free local LLM"]
    end

    subgraph API["🚀 FastAPI"]
        direction LR
        ROUTE["Routers"] --> INFRA["Infrastructure"]
    end

    UI["💻 React + TS Frontend<br/>Dashboard · Map · Search · Recommender · Model evaluation"]

    SRC --> ETL --> STORE --> AI --> API
    GE -.-> STORE
    STORE --> API
    API -->|HTTP / JSON| UI

    classDef store fill:#0b3d5c,stroke:#2b7cb3,color:#e6f2fb;
    classDef ai fill:#3d2b5c,stroke:#7c5cb3,color:#f0e6fb;
    class PG,DUCK,REDIS,MLF store;
    class ML,RAG ai;
```

### Data Pipeline

There are no data layers on disk: the database does the work. An earlier version of
this README described a medallion lake (raw → bronze → silver → gold) with Great
Expectations gating each layer. That was the plan in ADR-001, and it was never built.
This is what runs:

```mermaid
flowchart LR
    FILES["Open data files<br/>Price Paid · ONSPD · OSM"] --> STAGE["Staging table<br/>COPY, unlogged"]
    STAGE --> SQL["SQL<br/>address key · coordinates · H3"]
    SQL --> PG[("PostgreSQL + PostGIS<br/>addresses · sales")]
    PG --> FEAT["Feature and summary tables<br/>amenities · environment · growth"]
    FEAT --> SERVE["Models and API"]
    GE{{"Great Expectations<br/>after district loads<br/>results recorded"}} -.-> PG
```

- **The national load** (`scripts/load_price_paid_bulk.py`) copies the raw Price Paid
  CSV into an unlogged staging table, derives each address key, its coordinates (from
  the ONS Postcode Directory) and its H3 cells in SQL, then inserts the addresses and
  sales with `INSERT … SELECT`. No row is held in Python, so memory stays flat for all
  29.6M sales.
- **Features and summaries** are built by scripts into their own tables (amenity
  distances, environment, building form, coverage, price growth) and rebuilt after
  each load.
- **Data checks**: the district pipelines in `infrastructure/pipelines/` run Great
  Expectations suites after a successful load and store the results in
  `data_quality_runs`. A failed check is recorded and logged; it doesn't stop or roll
  back the load. The national bulk load doesn't run them.
- **Next step**: make a failed check stop a load before anything is written.

---

## Dataset Catalogue

Per-source detail, including every known data defect, is in
[docs/datasets/](docs/datasets/README.md).

| Dataset | Source | License | Update | Status |
|---------|--------|---------|--------|--------|
| Valuation roll — Mossel Bay | Mossel Bay Municipality (ArcGIS) | Public | Roll cycle | ✅ 41,572 |
| Valuation roll — Oudtshoorn | Oudtshoorn Municipality (ArcGIS) | Public | Roll cycle | ✅ 17,843 |
| Valuation roll — Theewaterskloof | Theewaterskloof Municipality (ArcGIS) | Public | Roll cycle | ✅ 17,105 |
| Valuation roll — Cape Town | City of Cape Town | Paid licence only | — | ❌ no public value layer |
| Valuation roll — George | George Municipality | Public | — | ❌ service withdrawn |
| Price Paid (sold prices) | HM Land Registry | OGL v3.0 | Monthly | ✅ 29,604,634 |
| Amenities | OpenStreetMap (Geofabrik) | ODbL | Daily | ✅ 552,631 |
| Elevation / terrain | Open-Meteo | Free, no key | Static | ✅ 6,755 cells |
| Postcode geocoding | ONS Postcode Directory | OGL v3.0 | Quarterly | ✅ 2,723,596 |
| Crime Statistics | SAPS | Public | Quarterly | ❌ pipeline written, never run |
| Economic Indicators | SARB | Public | Daily | ❌ pipeline written, never run |
| Census 2022 (10%) | StatsSA | CC-BY 4.0 | 10-year | ❌ pipeline written, never run |
| Water features / wildland vegetation | CCT Open Data, OSM | Public, ODbL | Ad hoc | ❌ removed — tables were empty |
| EPC (floor area, rating) | MHCLG | OGL v3.0 | Monthly | ⏳ pipeline written, needs credentials |
| UK properties **for sale** | — | — | — | ❌ [no free licensed feed exists](docs/datasets/uk-for-sale-listings.md) |

> ❌ means the pipeline exists in the repository but the table it writes to holds
> zero rows. These are listed honestly rather than marked ✅, because an audit
> found several were being advertised as working features while returning empty
> results. Flood and wildfire map layers were removed outright for that reason.

---

## Quick Start

### Prerequisites

- **Docker & Docker Compose** — runs PostgreSQL (PostGIS + pgvector + H3) and Redis
- **Python 3.12+**
- **Node.js 22** — pinned in `.nvmrc` (`cd frontend && nvm use`)
- *(Optional)* **[Ollama](https://ollama.com)** — powers the AI assistant with a free, local LLM

### 1. Clone and set up

```bash
git clone https://github.com/CarolienConradie/property-cortex.git
cd property-cortex
cp .env.example .env
```

### 2. Start infrastructure

Builds a Postgres image with PostGIS, pgvector, and H3 pre-installed (see `infra/postgres/Dockerfile`), plus Redis.

```bash
make db-start
```

### 3. Install dependencies

```bash
make dev                              # Python venv + dev extras
cd frontend && nvm use && npm install # Frontend (Node 22)
```

### 4. Run migrations and seed demo data

```bash
make db-migrate                                            # schema + extensions
PYTHONPATH=src/backend .venv/bin/python scripts/seed.py    # Cape Town demo dataset
```

### 5. Start development servers

```bash
# Terminal 1: Backend (http://localhost:8000, Vite proxies /api here)
make run-dev

# Terminal 2: Frontend
cd frontend && npm run dev
```

Open **http://localhost:5173** and sign in with the seeded demo account:

> **admin@propertycortex.dev** / **password123**

### (Optional) Enable the AI assistant — 100% free, local

The assistant runs Retrieval-Augmented Generation over the platform's own data. With no LLM running it falls back to deterministic retrieval; install Ollama for generated, grounded answers — no API key, no cost:

```bash
ollama serve          # in one terminal (brew install ollama first)
ollama pull llama3.2   # one-time model download
```

Configure via `LLM_PROVIDER` / `OLLAMA_MODEL` in `.env` (defaults to the local path).

### Reproduce the evaluation

Requires only the Postgres container (`make db-start`). No downloads — the extract
is committed.

```bash
make demo
```

### Build the public demo

A static build of the whole application with its data exported ahead of time —
no backend, no accounts, nothing to write to. See [docs/demo.md](docs/demo.md).

```bash
make demo-build   # exports the data, then builds frontend/dist-demo/
```

Roughly four minutes. It needs the local OpenStreetMap amenity extracts, which
are 84 MB and not committed, so the bundle is built on a machine that has them
rather than in CI. It deploys to Firebase Hosting on the Spark plan — no
payment method, and a project that runs out of quota stops serving rather than
billing.

### Run the tests

Requires the Postgres container to be running (`make db-start`).

```bash
make test   # pytest with coverage — 398 tests across 35 files (CI runs 391: it leaves out test_embeddings.py)
            # plus 96 frontend tests across 11 files (cd frontend && npm test)
```

### Full stack with Docker

```bash
make deploy
```

---

## Project Structure

```
property-cortex/
├── src/
│   └── backend/
│       └── app/
│           ├── api/v1/          # FastAPI routers
│           ├── core/            # Config, auth, logging
│           └── infrastructure/  # Everything that touches the outside
│               ├── db/          # SQLAlchemy models
│               ├── ml/          # evaluation · serving · training
│               ├── pipelines/   # Ingest + orchestrator
│               ├── quality/     # Great Expectations suites
│               ├── rag/         # pgvector store + local LLM
│               └── analytics/   # DuckDB engine
├── frontend/                    # React + TypeScript (Vite)
│   └── src/
│       ├── components/          # layout · map · charts · property · ui
│       ├── pages/               # 12 routed pages
│       ├── lib/                 # API client, formatting, basemap
│       └── stores/              # Zustand
├── alembic/versions/            # 24 migrations
├── data/
│   ├── demo/                    # Committed 24,180-sale real extract (`make demo`)
│   ├── raw/                     # Downloaded source files (gitignored)
│   └── models/                  # Fitted model + evaluation reports
├── docs/
│   ├── adr/                     # Decision records
│   ├── datasets/                # One page per source, with licence
│   └── ml/model-card.md         # Intended use, metrics, limitations
├── infra/
│   ├── postgres/                # PostGIS + pgvector image
│   ├── docker/                  # nginx config
│   └── helm/                    # Kubernetes chart (never deployed)
├── scripts/                     # Ingest and build scripts
├── tests/                       # 33 files
└── research/                    # jupytext notebooks
```

---

## API Overview

| Endpoint | Description |
|----------|-------------|
| `GET /health` | Liveness |
| `POST /api/v1/auth/register` · `login` · `refresh` · `logout` | JWT auth |
| `GET /api/v1/auth/me` · `PUT /me/password` | Current user |
| `GET · POST · DELETE /api/v1/auth/api-keys` | Scoped API keys |
| `GET /api/v1/properties/search` | Search with filters, sorting, pagination |
| `GET /api/v1/properties/{id}` | Property details |
| `GET /api/v1/properties/{id}/valuation` | Recorded sale history |
| `GET /api/v1/properties/coverage` | Rows, districts and medians held |
| `GET /api/v1/map/properties?bbox` | Map points, capped per zoom |
| `GET /api/v1/map/amenities?bbox` | Amenity layer |
| `GET /api/v1/map/coverage` | District footprints as GeoJSON |
| `GET /api/v1/ml/evaluation?country=GB` | The honest evaluation artifact |
| `GET /api/v1/ml/valuation/{id}` | Prediction, interval and SHAP breakdown |
| `POST /api/v1/recommender/recommendations` | Ranked properties for a brief |
| `GET /api/v1/recommender/preferences` | The preference vocabulary |
| `POST /api/v1/recommender/appraise` | Price-check an asking price |
| `GET /api/v1/admin/*` | Stats, pipelines, quality, models, sources, logs |
| `POST /api/v1/admin/etl/trigger/{pipeline}` | Run one pipeline |
| `POST · GET /api/v1/assistant/ask` · `context` · `index` | RAG assistant |

Everything under `/admin`, `/assistant` and the account half of `/auth` requires a
bearer token; the rest is public.

This table used to list seventeen endpoints, of which twelve did not exist — `/suburbs`,
`/market`, `/investment` and five `/ml/predict` variants that were either removed when
their tables turned out to be empty or never built. None of the endpoints that do exist
were listed.

---

## Machine Learning Models

### Valuation model — measured

The only model here with a defensible, independently measured score. Full numbers in
the [model card](docs/ml/model-card.md).

| Model | Algorithm | Target | Honest R² | Median error |
|---|---|---|---:|---:|
| Valuation (ZA) | LightGBM on `log(value)` | Municipal market value | **0.497** | **61%** |
| Baseline (ZA) | H3 cell median | Municipal market value | −0.155 | 78% |
| Valuation (GB) | LightGBM on `log(price)` | Recorded sale price | **0.679** | **26%** |
| Baseline (GB) | H3 cell median | Recorded sale price | 0.223 | 42% |

Scored under **spatial block cross-validation** — each model beats its baseline, and all
four numbers are far below what a random split would report. The UK baseline once ran
the model close — at 0.319 against 0.431 — and briefly beat it; with build form and
tenure the model now clears it by a wide margin.

### The intervals now carry a guarantee, and it cost 21% of their width

Prediction intervals used to come from quantile regression, which offers **no coverage
guarantee** — and did not deliver one. Built for 80%, the UK interval measured 74%.

They are now conformalised, calibrated on whole H3 blocks held out of training, and
measure **80.2% against a nominal 80%** on 2,000,006 sales. The cost is width: 3.02×
rather than 2.50×.

| Interval | Coverage | Median width |
|---|---:|---:|
| Quantile regression — what was served | 0.741 | 2.57× |
| Quantile regression, smaller training set¹ | 0.721 | 2.50× |
| Conformal, calibrated in-sample | 0.721 | 2.50× |
| **Conformal, calibrated on held-out blocks** | **0.802** | **3.02×** |

¹ The conformal rows hold a quarter of each training fold back to calibrate on, so
their quantile models see 60% of the data rather than 80%. Rows two and three are the
controlled pair — identical models, and only the calibration differs.

**The third row is the point.** Calibrated on a random sample of its own training
rows, the correction came out at −0.0001 to −0.0007 — essentially zero, and slightly
negative, so it made the interval marginally *worse* (0.7214 → 0.7210) while carrying
the language of a guarantee. Conformal prediction only guarantees coverage when the calibration rows are
exchangeable with the rows being predicted, and rows from neighbourhoods the model
trained on are not. **Where the calibration rows come from is the result**, not the
method's name.

A correction is also computed per build form, which brings every form from a 0.673–0.775
spread to within about a point of nominal — and terraced houses needed 4.8× the
correction detached ones did. Full numbers, and the two qualifications the served
correction carries, are in the [model card](docs/ml/model-card.md#prediction-intervals).

One thing that did not reproduce: the artifact has recorded 64% coverage since
September and the same configuration measures 74% today. Both are in the file; the
likely cause is that the underlying rows moved, and it is labelled as an inference
rather than a measurement.

### Other models — not independently validated

The platform also ships rental prediction, appreciation forecasting, an investment
score, neighbourhood clustering (K-Means + HDBSCAN) and similar-property search
(KNN + embeddings), with SHAP explanations and feature importance.

**These carry no validated accuracy figures.** They were built against the synthetic
seed dataset and have not been re-evaluated under spatial cross-validation on real data.
Earlier revisions of this README quoted accuracy percentages for them; those numbers had
no defensible basis and have been removed rather than restated. Treat these models as
demonstrations of the platform's architecture, not as measured results.

---

## Status

This section used to be a six-phase roadmap with Phases 2 through 6 entirely
unticked — while the deck.gl map, H3 aggregation, SHAP explanations, the valuation
model and the RAG assistant were all shipping. It described a plan the repository had
already overtaken, which is the same defect as an empty table behind a ✅. What
follows is what is actually here, in the three categories that matter.

### Built and measured

Independently evaluated, with the numbers above and in the
[model card](docs/ml/model-card.md).

- [x] National bulk load: `COPY` into a staging table, then set-based SQL, with flat memory
- [x] Great Expectations checks after district pipeline loads, stored in `data_quality_runs` (they record failures; they don't block a load yet)
- [x] HM Land Registry Price Paid ingest — 29,604,634 sales, all of England and Wales
- [x] ONS Postcode Directory geocoding (2,723,596 postcodes) and OSM amenity pipeline (552,631)
- [x] Feature engineering: amenity distances, environment, build form, tenure, new build, `sale_year`
- [x] Valuation model under five split strategies — random, spatial block, cross-district, temporal, plus feature ablation
- [x] **Temporal validation** — rolling origin, plus error by forecast horizon and a `sale_year` ablation
- [x] **Conformal prediction intervals**, calibrated on held-out H3 blocks — 80.4% coverage against a nominal 80%
- [x] Repeat-sales growth index, built once per ingest
- [x] Preference recommender and asking-price appraisal, priced by held-out fold models
- [x] Property search, interactive map, H3 aggregation, coverage map
- [x] SHAP per-property explanations, as multipliers rather than a currency waterfall
- [x] Model evaluation page — the honest metrics, in the app
- [x] **`make demo`** — reproduces the five-way evaluation on a committed 24,180-sale
      real extract in about two minutes, with no downloads
- [x] **Model staleness reporting** — every prediction says how many years past its
      training data it reaches and the drift the temporal evaluation measures there;
      past 5% the property page says the estimate is likely too low

### Built, not independently validated

These run. None carries a defensible accuracy figure, for the reasons under
*Other models* above — they were built against the synthetic seed data and have not
been re-evaluated on real data under spatial cross-validation.

- [x] Rental prediction, appreciation forecasting, investment score
- [x] Neighbourhood clustering (K-Means + HDBSCAN), similar-property search
- [x] Optuna hyperparameter search and MLflow tracking (wired, not part of any published result)
- [x] RAG assistant over the platform's own data (local Ollama, falls back to deterministic retrieval)

### Not built

Listed because earlier versions of this file implied they were planned work in
progress rather than ideas.

- [ ] EPC floor area and energy rating — [pipeline written, awaiting credentials](docs/datasets/README.md)
- [ ] External validation against the official UK House Price Index
- [ ] Isochrone analysis, walkability scoring, PDF reports, portfolio tracking
- [ ] A publicly hosted demo — the app itself still runs locally under Docker
      Compose only; `make demo` reproduces the evaluation but does not host the app
- [ ] *Automated* scheduled retraining — not possible on free infrastructure: the
      database is 19 GB on one machine, GitHub Actions cannot reach it, and every free
      host that could run PostGIS at this size wants a card. `make retrain` rebuilds the
      chain in one command and every prediction reports its own drift, but nothing runs
      it on a timer
- [ ] Interval coverage over time — the conformal correction is calibrated across space
      within one period, so nothing measures what an 80% interval achieves a year on

Pipelines that exist but write to empty tables (SAPS crime, SARB, Census) are marked
❌ in the [dataset catalogue](#dataset-catalogue) rather than listed here as progress.

---

## Contributing

This is a personal portfolio project rather than a collaborative one, so there
is no contribution process — and the `CONTRIBUTING.md` this section used to link to was
never written, which is the kind of thing an audit of this repository keeps
finding. Ideas and corrections are welcome by email or issue.

If you want to check something rather than read about it, `make demo` reproduces
the central result in about ninety seconds and needs no data of your own.

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Data Attribution

The app shows the first two under every page, in each publisher's own wording.

- **HM Land Registry Price Paid** — Contains HM Land Registry data © Crown copyright and
  database right 2026. This data is licensed under the
  [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
- **ONS Postcode Directory** (February 2026) — Contains OS data © Crown copyright and
  database right 2026. Contains Royal Mail data © Royal Mail copyright and database right
  2026. Source: Office for National Statistics licensed under the Open Government Licence
  v.3.0.
- **OpenStreetMap** data © OpenStreetMap contributors (ODbL), credited on the map by its
  attribution control
- **Municipal valuation rolls** (Public data per MPRA)

---

## Documentation

| Document | What it is |
|---|---|
| [Model card](docs/ml/model-card.md) | Intended use, every measured figure, and the limitations in full |
| [Dataset catalogue](docs/datasets/README.md) | One page per source, including the ones that do not work |
| [Demo extract](docs/datasets/demo-extract.md) | What `make demo` loads, and what it cannot show |
| [60-second demo script](docs/demo-script.md) | How to show this project to someone in a minute |
| [Domain model](docs/architecture/domain-model.md) | The entities and how they relate |

## Architecture Decisions

Key ADRs are documented in [docs/adr/](docs/adr/):

- [ADR-001: Project Goals and Architecture](docs/adr/ADR-001-project-goals-and-architecture.md)
- [ADR-002: Data Sources and Licensing](docs/adr/ADR-002-data-sources-and-licensing.md)

---

*Built for England and Wales, on HM Land Registry open data.* 🏡
