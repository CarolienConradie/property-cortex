# Domain Model

## Core Entities

```
Country (1) ──> Province (1) ──> Municipality (1) ──> City (1) ──> Town (1) ──> Suburb (1) ──> Street (1) ──> Property
```

## Entity Relationship Diagram

```
┌─────────────────────┐       ┌─────────────────────┐
│     Province        │       │    Municipality      │
│─────────────────────│       │─────────────────────│
│ code: str           │──┐    │ code: str           │
│ name: str           │  │─── │ name: str           │
│ geometry: Geometry  │  │    │ province_code: str   │
│ area_sq_km: float   │  │    │ geometry: Geometry   │
│ population: int     │  │    │ population: int      │
│ created_at: datetime│  │    │ h3_8_index: str[]    │
└─────────────────────┘  │    └─────────────────────┘
                          │    ┌─────────────────────┐
                          │    │       City          │
                          │    │─────────────────────│
                          ├─── │ code: str           │
                          │    │ name: str           │
                          │    │ municipality_code   │
                          │    │ geometry: Geometry   │
                          │    │ population: int      │
                          │    └─────────────────────┘
                          │    ┌─────────────────────┐
                          │    │       Town          │
                          │    │─────────────────────│
                          ├─── │ code: str           │
                          │    │ name: str           │
                          │    │ city_code: str      │
                          │    │ geometry: Geometry   │
                          │    │ population: int     │
                          │    └─────────────────────┘
                          │    ┌─────────────────────┐
                          │    │      Suburb         │
                          │    │─────────────────────│
                          └─── │ code: str           │
                               │ name: str           │
                               │ town_code: str      │
                               │ geometry: Geometry   │
                               │ population: int     │
                               │ avg_income: Decimal  │
                               │ crime_index: float   │
                               │ walk_score: float    │
                               │ transit_score: float │
                               │ h3_8_index: str[]    │
                               └─────────────────────┘
                                        │
                                        ▼
                               ┌─────────────────────┐
                               │      Street         │
                               │─────────────────────│
                               │ code: str           │
                               │ name: str           │
                               │ suburb_code: str    │
                               │ geometry: LineString │
                               │ h3_8_index: str[]   │
                               └─────────────────────┘
                                        │
                                        ▼
                        ┌─────────────────────────────┐
                        │         Property            │
                        │─────────────────────────────│
                        │ id: UUID                    │
                        │ sg_code_21: str (UPI)       │
                        │ street_code: str            │
                        │ property_type: PropertyType │
                        │ erf_number: str             │
                        │ portion: str                │
                        │ latitude: Decimal           │
                        │ longitude: Decimal          │
                        │ geometry: Geometry(Point)   │
                        │ h3_8: str                   │
                        │ erf_size_sq_m: Decimal      │
                        │ floor_area_sq_m: Decimal    │
                        │ bedrooms: int               │
                        │ bathrooms: int               │
                        │ parking: int                │
                        │ garage: int                 │
                        │ has_pool: bool              │
                        │ has_security: bool          │
                        │ has_fibre: bool             │
                        │ has_solar: bool             │
                        │ has_inverter: bool          │
                        │ has_borehole: bool          │
                        │ is_estate: bool             │
                        │ zoning: ZoningType          │
                        │ year_built: int             │
                        │ condition: ConditionType    │
                        │ created_at: datetime        │
                        │ updated_at: datetime        │
                        └─────────────────────────────┘
                                    │
                        ┌───────────┴───────────┐
                        ▼                       ▼
              ┌─────────────────┐   ┌─────────────────┐
              │  PropertySale    │   │ PropertyValuation│
              │─────────────────│   │─────────────────│
              │ id: UUID        │   │ id: UUID         │
              │ property_id:UUID│   │ property_id:UUID │
              │ sale_date: date │   │ valuation_date   │
              │ sale_price: Dec │   │ market_value:Dec │
              │ deed_number:str │   │ source: Valuation│
              │ buyer_type: str │   │ roll_year: int   │
              │ seller_type: str│   │ category: str    │
              │ created_at      │   │ created_at       │
              └─────────────────┘   └─────────────────┘

┌─────────────────────┐   ┌─────────────────────┐
│   Amenity (OSM)     │   │  CrimeRecord (SAPS)  │
│─────────────────────│   │─────────────────────│
│ id: UUID            │   │ id: UUID            │
│ osm_id: bigint      │   │ police_station: str  │
│ amenity_type: str   │   │ crime_category: str   │
│ name: str           │   │ incident_count: int  │
│ latitude: Decimal   │   │ year: int           │
│ longitude: Decimal  │   │ quarter: int        │
│ geometry: Point     │   │ created_at          │
│ suburb_code: str    │   └─────────────────────┘
│ h3_8: str           │
└─────────────────────┘

┌─────────────────────┐   ┌─────────────────────┐
│  EconomicIndicator   │   │  ML Prediction      │
│─────────────────────│   │─────────────────────│
│ id: UUID            │   │ id: UUID            │
│ indicator_code: str  │   │ property_id: UUID   │
│ indicator_name: str  │   │ model_name: str     │
│ value: Decimal       │   │ prediction: Decimal  │
│ date: date          │   │ lower_bound: Decimal  │
│ frequency: str      │   │ upper_bound: Decimal  │
│ source: str         │   │ confidence: float    │
│ created_at          │   │ features_json: JSON  │
└─────────────────────┘   │ shap_values: JSON   │
                          │ prediction_date     │
                          │ created_at          │
                          └─────────────────────┘

┌─────────────────────────┐
│   NeighbourhoodCluster   │
│─────────────────────────│
│ id: UUID                │
│ cluster_id: int         │
│ cluster_name: str       │
│ cluster_description: str│
│ centroid_lat: Decimal   │
│ centroid_lon: Decimal   │
│ suburbs: str[]          │
│ characteristics: JSON   │
│ created_at              │
└─────────────────────────┘

## Value Objects

- GeoLocation: (latitude, longitude, h3_index)
- Address: (street, suburb, town, city, province, country, postal_code)
- Price: (amount, currency, timestamp)
- PropertyFeatures: (bedrooms, bathrooms, parking, pool, etc.)
- MarketStats: (median_price, avg_price, volatility, inventory)
- InvestmentScore: (score, components, weights, explanation)
