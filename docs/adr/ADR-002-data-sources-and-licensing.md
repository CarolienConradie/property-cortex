# ADR-002: Data Sources and Licensing

## Status

Accepted

## Context

Property Cortex needs diverse data sources for property intelligence. We must respect licensing, terms of service, and legal constraints.

## Decision

### Approved Data Sources

| Source | Data | License | Access Method | Update Frequency |
|--------|------|---------|---------------|------------------|
| City of Cape Town | Valuation Roll (GV2025) | Open public data | Web portal + API | Annual + supplementary |
| Surveyor-General (CSG) | Cadastral boundaries | Open public data | GIS web services | Quarterly |
| StatsSA | Census 2022 (10% sample) | CC-BY 4.0 | Direct download | Every 10 years |
| StatsSA | CPI, time series | Open public data | Web download | Monthly |
| SAPS | Crime statistics | Public data | Quarterly PDF/Excel | Quarterly |
| OpenStreetMap | Roads, amenities, buildings | ODbL | Geofabrik download | Daily |
| SARB | Repo rate, prime rate, CPI | Open public data | REST API | Daily/Monthly |
| Deeds Office | Property transactions | Paid API | DeedsWeb | Real-time |

### NOT Approved

- **Property24**: Terms of Service prohibit scraping. Only use if we obtain written permission or use their official Property Data product.
- **Private Property**: Similar restrictions.

### Data Usage Principles

1. Always respect license terms
2. Attribute data sources in dashboards
3. Cache data to minimize API calls
4. Version all datasets
5. Document data quality issues transparently

## Consequences

### Positive

- Clearly defined legal boundaries
- Open data where possible
- Attribution ensures compliance

### Negative

- Limited transaction data without Deeds Office API (cost)
- Census data only every 10 years
- Crime data is quarterly, not real-time

### Mitigations

- Impute/predict between census years using growth models
- Use OSM as primary geospatial layer
- Supplement with synthetic data where gaps exist
