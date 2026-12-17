# ADR-001: Project Goals and Architecture

## Status

Accepted

**Amended 17 Dec 2026:** the medallion layers (bronze, silver, gold) described below were never built. Data is loaded with `COPY` into a staging table and then into Postgres with SQL. Great Expectations checks run after the district pipeline loads and record their results without stopping the load. See the README's Data Pipeline section.

## Context

We are building Property Cortex, an open-source property intelligence platform for South Africa. The platform must support the entire country from day one while initially focusing on Cape Town.

## Decision

### Architecture Style

Clean Architecture with Domain-Driven Design. This gives us:
- Independence of frameworks
- Testability
- Independence of UI
- Independence of database
- Independence of external agencies

### Backend Architecture

- **API Layer**: FastAPI with Pydantic v2 for validation
- **Service Layer**: Business logic isolated in domain services
- **Repository Layer**: Data access via repository pattern
- **Domain Layer**: Rich domain models with entities and value objects
- **Infrastructure Layer**: All external concerns (DB, cache, external APIs)

### Data Architecture

Medallion Architecture (Bronze/Silver/Gold layer):
- **Bronze**: Raw ingested data, immutable
- **Silver**: Cleaned, validated, deduplicated data
- **Gold**: Aggregated, business-ready datasets
- **Feature Store**: ML features served from a dedicated layer

### Database Strategy

- **PostgreSQL + PostGIS**: Primary operational database
- **DuckDB**: Analytics queries and ETL
- **Redis**: Caching, session management, rate limiting
- **H3 Spatial Indexing**: For hexagonal grid aggregations

### Machine Learning Architecture

- Multiple specialized models (not one monolithic model)
- Feature store separates feature computation from model training
- Quantile regression for confidence intervals
- SHAP for explainability
- MLflow for experiment tracking

### Frontend Architecture

- React + TypeScript with Vite
- Tailwind CSS + shadcn/ui for UI
- TanStack Query for data fetching
- Framer Motion for animations
- Deck.gl + Leaflet for geospatial visualizations
- Zustand for state management

### Infrastructure

- Docker Compose for local development
- GitHub Actions for CI/CD
- Ruff + Black for Python linting
- Pytest for testing

## Consequences

### Positive

- Clean separation of concerns enables independent evolution
- DDD aligns well with the complex property domain
- Medallion architecture provides data quality guarantees
- Multiple ML models allow specialized optimization

### Negative

- Higher initial complexity
- More boilerplate code needed
- Team needs to understand DDD and Clean Architecture patterns

### Mitigations

- Use well-documented patterns throughout
- Automate code generation where possible
- Comprehensive tests prevent regression
