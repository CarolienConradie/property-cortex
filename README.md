# Property Cortex 🏠

### South African Property Intelligence Platform

[![CI](https://github.com/CarolienConradie/property-cortex/actions/workflows/ci.yml/badge.svg)](https://github.com/CarolienConradie/property-cortex/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.3-61DAFB)](https://react.dev/)
[![PostGIS](https://img.shields.io/badge/PostGIS-16-336791)](https://postgis.net/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> A property intelligence platform for South Africa — and an argument about how to
> evaluate the model inside it.

---

## The question this project answers

**How much of a property model's apparent accuracy is an illusion?**

Property values are spatially autocorrelated: two erven on the same street are
near-duplicates. Random k-fold puts one in training and its neighbour in the test set,
so the model is scored on rows it has effectively already seen.

Below is one LightGBM model, one feature set, and 34,948 **real** municipal valuations
from two Western Cape towns. The only thing that changes between rows is **how the data
is divided**.

| Evaluation | R² | Median error | What it means |
|---|---:|---:|---|
| Leaky features + random k-fold | **0.887** | 15% | The number a careless analysis publishes |
| Correct features + random k-fold | **0.860** | 17% | Still wrong — the split is the larger leak |
| **Correct features + spatial blocks** | **0.469** | **68%** | **Honest: performance in an unseen neighbourhood** |
| Correct features + cross-town | **−0.484** | 162% | Worse than predicting the mean, in an unseen town |

**The naive number is roughly double the honest one.** Under random k-fold, 100% of test
neighbourhoods also appear in training; under spatial blocking, none do.

A median error of 68% means **this model must not be used to value an individual
property**. That limitation is stated in the [model card](docs/ml/model-card.md), shown
in the app itself, and pinned by a regression test that fails if spatial-block R² drifts
back towards the random-split score.

➜ **[Read the analysis](research/02_leakage_and_evaluation.ipynb)** ·
**[Model card](docs/ml/model-card.md)** ·
**[Live evaluation page](#screenshots)** (`/model-evaluation`)

### Why the data is real

The valuation model in this repository was previously trained on properties invented by
`scripts/seed.py` with `random.uniform`. Its synthetic median was **16× the real one**.

It now trains only on published municipal valuation rolls — Oudtshoorn and
Theewaterskloof, ingested from open ArcGIS services — enforced by a provenance filter
(`source LIKE 'valuation_roll_%'`) so synthetic rows cannot be trained on by accident.
Owner names and account arrears are exposed by both services and are **deliberately never
requested**. See [docs/datasets/](docs/datasets/README.md).

---

## Overview

Property Cortex combines geospatial analysis, machine learning, economic indicators and
visualisation for South African property. Beyond the evaluation work above it includes
PostGIS-backed suburb analytics, an interactive deck.gl map, OSM amenity and crime
pipelines, SARB economic indicators, and a RAG assistant grounded by a local LLM.

**Data coverage**: Oudtshoorn + Theewaterskloof (real valuations) · Cape Town (amenities,
crime, suburbs) · **Architected for**: the entire country

---

## Screenshots

<p align="center">
  <img src="docs/assets/screenshots/dashboard.png" alt="Property Intelligence Dashboard — headline stats, live economic indicators, and metro highlights" width="900"/>
  <br/>
  <em>Property Intelligence Dashboard — live SARB indicators, metro highlights, and per-suburb weather</em>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/amenities-map.png" alt="Interactive map with amenities colour-coded by category and a legend that filters"/></td>
    <td width="50%"><img src="docs/assets/screenshots/fire-risk-map.png" alt="Interactive map showing wildfire risk zones across the Cape Town metro"/></td>
  </tr>
  <tr>
    <td align="center"><em>Amenities — deck.gl + MapLibre on free OSM tiles, colour-coded by category with a legend that doubles as a filter</em></td>
    <td align="center"><em>Wildfire risk — vegetated wildland zones (Table Mountain chain, nature reserves) graded high / medium / low</em></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/screenshots/ai-assistant.png" alt="AI assistant answering with a grounded, cited response from a free local LLM"/></td>
    <td width="50%"><img src="docs/assets/screenshots/suburb-explorer.png" alt="Suburb explorer with a data-driven scorecard radar"/></td>
  </tr>
  <tr>
    <td align="center"><em>AI assistant — RAG over the platform's own data, grounded by a <strong>free local LLM</strong> (Ollama)</em></td>
    <td align="center"><em>Suburb explorer — value, growth, safety, schools, transport &amp; amenities scored from real data</em></td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/assets/screenshots/market-trends.png" alt="Market trends — suburb-level price and sales-volume history"/></td>
  </tr>
  <tr>
    <td colspan="2" align="center"><em>Market trends — suburb-level median/average price and sales-volume history</em></td>
  </tr>
</table>

---

## Features

### Intelligence
- Automated Property Valuation (ensemble ML models)
- Rental Income Prediction
- Long-term Appreciation Forecasting
- Investment Scoring (0–100 with transparent weighting)
- Buy / Hold / Wait Recommendations
- Undervalued Property Detection
- Similar Property Engine
- Neighbourhood Clustering
- AI Assistant — RAG over the platform's own data, grounded by a **free local LLM** (Ollama), with graceful fallback to deterministic retrieval when no model is running

### Geospatial
- Interactive map with Deck.gl + MapLibre (free, open-source basemaps — no API token required)
- PostGIS spatial queries
- H3 hexagonal spatial aggregation
- Drive-time and walkability analysis
- Amenity density heatmaps
- Flood zone and environmental overlays
- Suburb boundary visualisations

### Data
- Municipal valuation roll integration
- OpenStreetMap (roads, amenities, buildings)
- SAPS crime statistics
- SARB economic indicators (repo rate, CPI, prime)
- Census 2022 demographics
- Medallion architecture (Bronze → Silver → Gold → Feature Store)

### Dashboard
- National overview
- Province and City explorers
- Suburb deep-dive with scorecards
- Interactive map with layer control
- Market trend charts
- Investment calculator
- Portfolio tracker
- Prediction and SHAP explainability views

---

## Tech Stack

### Frontend
| Technology | Purpose |
|-----------|---------|
| React 18 + TypeScript | UI framework |
| Vite | Build tool |
| Tailwind CSS | Styling |
| shadcn/ui + Radix | Component library |
| TanStack Query | Data fetching |
| Framer Motion | Animations |
| Deck.gl + Mapbox GL | Geospatial visualisation |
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
| Redis | Caching |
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
| Quantile Regression | Confidence intervals |

### Infrastructure
| Technology | Purpose |
|-----------|---------|
| Docker + Compose | Containerisation |
| GitHub Actions | CI/CD |
| Ruff + Black | Linting / Formatting |
| Pytest | Testing |
| Pre-commit | Git hooks |
| MkDocs | Documentation |

---

## Architecture

```mermaid
flowchart TB
    subgraph SRC["📥 Data Sources"]
        direction LR
        OSM["OpenStreetMap"]
        SAPS["SAPS Crime"]
        SARB["SARB Economics"]
        CENSUS["Census 2022"]
        LIST["Property Listings"]
    end

    subgraph ETL["⚙️ ETL — Medallion Pipelines (orchestrated)"]
        direction LR
        RAW["Raw"] --> BRONZE["Bronze"] --> SILVER["Silver"] --> GOLD["Gold"] --> FS["Feature Store"]
    end

    GE{{"Great Expectations<br/>data validation"}}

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

    subgraph API["🚀 FastAPI — Clean Architecture / DDD"]
        direction LR
        ROUTE["Routers"] --> SVC["Services"] --> DOM["Domain"] --> INFRA["Infrastructure"]
    end

    UI["💻 React + TS Frontend<br/>Dashboard · Map · AI Assistant · Market · Data Quality"]

    SRC --> ETL --> GE --> STORE --> AI --> API
    STORE --> API
    API -->|HTTP / JSON| UI

    classDef store fill:#0b3d5c,stroke:#2b7cb3,color:#e6f2fb;
    classDef ai fill:#3d2b5c,stroke:#7c5cb3,color:#f0e6fb;
    class PG,DUCK,REDIS,MLF store;
    class ML,RAG ai;
```

### Data Pipeline (Medallion Architecture)

Each source flows through validated, versioned layers before reaching the models and the API:

```mermaid
flowchart LR
    RAW["Raw<br/>as-ingested"] --> BRONZE["Bronze<br/>typed · deduped"]
    BRONZE --> SILVER["Silver<br/>cleaned · conformed"]
    SILVER --> GOLD["Gold<br/>business aggregates"]
    GOLD --> FS["Feature Store<br/>ML-ready features"]
    FS --> SERVE["Serving<br/>models · RAG · API"]
    GE{{"Great Expectations<br/>gates each layer"}} -.-> BRONZE & SILVER & GOLD
```

---

## Dataset Catalogue

Per-source detail, including every known data defect, is in
[docs/datasets/](docs/datasets/README.md).

| Dataset | Source | License | Update | Status |
|---------|--------|---------|--------|--------|
| Valuation roll — Oudtshoorn | Oudtshoorn Municipality (ArcGIS) | Public | Roll cycle | ✅ 17,843 |
| Valuation roll — Theewaterskloof | Theewaterskloof Municipality (ArcGIS) | Public | Roll cycle | ✅ 17,105 |
| Valuation roll — Cape Town | City of Cape Town | Paid licence only | — | ❌ no public value layer |
| Valuation roll — George | George Municipality | Public | — | ❌ service withdrawn |
| Cadastral Boundaries | Surveyor-General | Public | Quarterly | ✅ |
| Roads / Amenities / Buildings | OpenStreetMap | ODbL | Daily | ✅ |
| Crime Statistics | SAPS | Public | Quarterly | ✅ |
| Economic Indicators | SARB | Public | Daily | ✅ |
| Census 2022 (10%) | StatsSA | CC-BY 4.0 | 10-year | ✅ |
| Water Features (flood proxy) | City of Cape Town Open Data | Public | Ad hoc | ✅ |
| Wildland Vegetation (fire risk) | OpenStreetMap (Overpass) | ODbL | Daily | ✅ |
| Property Transactions | Deeds Office | Paid | Real-time | ⏳ |

> Loaders: `scripts/load_flood_data.py` (CCT water features) and `scripts/load_fire_data.py` (OSM wildland vegetation via the free Overpass API).

---

## Quick Start

### Prerequisites

- **Docker & Docker Compose** — runs PostgreSQL (PostGIS + pgvector + H3) and Redis
- **Python 3.12+**
- **Node.js 18+** — 20 LTS recommended; a `.nvmrc` is provided (`cd frontend && nvm use`)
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
cd frontend && nvm use && npm install # Frontend (Node 18+)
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

### Run the tests

Requires the Postgres container to be running (`make db-start`).

```bash
make test   # pytest with coverage — 100+ tests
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
│   ├── backend/
│   │   └── app/
│   │       ├── api/            # FastAPI routes
│   │       │   └── v1/         # API version 1
│   │       ├── core/           # Config, settings
│   │       ├── domain/         # Domain entities, value objects
│   │       │   ├── entities/   # Business entities
│   │       │   └── services/   # Domain services
│   │       └── infrastructure/ # DB, cache, ML, external services
│   │           ├── db/         # Models, migrations
│   │           ├── ml/         # ML pipeline, serving
│   │           └── external/   # API clients
│   └── frontend/
│       └── src/
│           ├── components/     # React components
│           │   ├── layout/     # Sidebar, TopBar
│           │   ├── map/        # Map components
│           │   ├── charts/     # Chart components
│           │   └── ui/         # Shared UI primitives
│           ├── pages/          # Route pages
│           ├── lib/            # Utilities, API client
│           ├── stores/         # Zustand stores
│           └── types/          # TypeScript types
├── data/                       # Data lake (gitignored)
│   ├── raw/                    # Raw data
│   ├── bronze/                 # Cleaned data
│   ├── silver/                 # Enriched data
│   ├── gold/                   # Business-ready
│   └── feature_store/          # ML features
├── docs/                       # Documentation
│   ├── adr/                    # Architecture Decision Records
│   ├── architecture/           # System diagrams
│   ├── datasets/               # Dataset documentation
│   └── ml/                     # ML methodology
├── infra/                      # Infrastructure
│   ├── docker/                 # Docker configs
│   └── monitoring/             # Grafana, Prometheus
├── tests/                      # Test suite
├── notebooks/                  # Jupyter notebooks
├── research/                   # Research artifacts
└── scripts/                    # Utility scripts
```

---

## API Overview

| Endpoint | Description |
|----------|-------------|
| `GET /api/v1/properties/search` | Search properties with filters |
| `GET /api/v1/properties/{id}` | Get property details |
| `GET /api/v1/properties/{id}/valuation` | Get valuation history |
| `GET /api/v1/suburbs/search` | Search suburbs |
| `GET /api/v1/suburbs/{code}/stats` | Suburb analytics |
| `GET /api/v1/map/properties?bbox` | Map property tiles |
| `GET /api/v1/map/amenities?bbox` | Map amenity layer |
| `GET /api/v1/market/trends/{suburb}` | Market time-series |
| `GET /api/v1/market/economic` | Economic indicators |
| `GET /api/v1/ml/predict/{id}` | Property valuation |
| `GET /api/v1/ml/predict/{id}/rental` | Rental prediction |
| `GET /api/v1/ml/predict/{id}/appreciation` | Appreciation forecast |
| `GET /api/v1/ml/explanations/{id}` | SHAP explanation |
| `GET /api/v1/ml/similar/{id}` | Similar properties |
| `GET /api/v1/investment/score/{id}` | Investment score |
| `GET /api/v1/investment/calculator` | Investment calculator |
| `GET /api/v1/investment/recommendation` | Buy/hold/wait |

---

## Machine Learning Models

### Valuation model — measured

The only model here with a defensible, independently measured score. Full numbers in
the [model card](docs/ml/model-card.md).

| Model | Algorithm | Target | Honest R² | Median error |
|---|---|---|---:|---:|
| Valuation | LightGBM on `log(value)` | Municipal market value | **0.469** | **68%** |
| Baseline | H3 cell median | Municipal market value | −0.097 | 76% |

Scored under **spatial block cross-validation** on 34,948 real valuations — the model
beats its baseline, and both numbers are far below what a random split would report.

Prediction intervals come from quantile regression and are **honestly miscalibrated**:
built for 80% coverage, they achieve 52% while already being 3.9× wide. Reported rather
than hidden, because an over-confident interval is more dangerous than a wide one.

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

## Roadmap

### Phase 1 — Foundation ✅
- [x] Research & data sourcing
- [x] Architecture design (Clean + DDD + Medallion)
- [x] Database schema (PostGIS + H3)
- [x] Project scaffolding

### Phase 2 — Core Data (In Progress)
- [ ] ETL for Cape Town valuation rolls
- [ ] OSM import pipeline
- [ ] SAPS crime statistics ETL
- [ ] SARB economic data pipeline
- [ ] Basic property search API

### Phase 3 — Machine Learning
- [ ] Feature engineering pipeline
- [ ] Ensemble valuation model
- [ ] Rental prediction model
- [ ] Model training with Optuna
- [ ] MLflow experiment tracking
- [ ] SHAP explainability integration

### Phase 4 — Geospatial Intelligence
- [ ] Interactive map with Deck.gl
- [ ] H3 hexagon aggregation
- [ ] Heatmap layers
- [ ] Isochrone analysis
- [ ] Walkability scoring

### Phase 5 — Investment Tools
- [ ] Investment scoring engine
- [ ] Buy/hold/wait recommendations
- [ ] Portfolio tracker
- [ ] Alert system
- [ ] PDF report generation

### Phase 6 — AI Assistant
- [ ] RAG pipeline over structured data
- [ ] Natural language property search
- [ ] Conversational analysis
- [ ] Auto-generated insights

---

## Contributing

This is a portfolio project and learning platform. Contributions, ideas, and discussions are welcome.

See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for guidelines.

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Data Attribution

- **OpenStreetMap** data © OpenStreetMap contributors (ODbL)
- **Statistics South Africa** data © StatsSA (CC-BY 4.0)
- **South African Police Service** crime statistics (Public data)
- **South African Reserve Bank** economic data (Public data)
- **Municipal valuation rolls** (Public data per MPRA)

---

## Architecture Decisions

Key ADRs are documented in [docs/adr/](docs/adr/):

- [ADR-001: Project Goals and Architecture](docs/adr/ADR-001-project-goals-and-architecture.md)
- [ADR-002: Data Sources and Licensing](docs/adr/ADR-002-data-sources-and-licensing.md)

---

*Built with dedication to South African property intelligence.* 🏡
