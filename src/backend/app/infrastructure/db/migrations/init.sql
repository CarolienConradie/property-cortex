-- Property Cortex: Database Initialization
-- PostgreSQL + PostGIS + H3 + pgvector

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;
CREATE EXTENSION IF NOT EXISTS h3;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS uuid-ossp;
CREATE EXTENSION IF NOT EXISTS vector;

-- Enable trigram indexing for fuzzy text search
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Create schema
CREATE SCHEMA IF NOT EXISTS property_cortex;

-- Set search path
SET search_path TO property_cortex, public;

-- Function: Update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Function: Auto-generate H3 indexes from geometry
CREATE OR REPLACE FUNCTION auto_generate_h3()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.location IS NOT NULL THEN
        NEW.h3_8 = h3_lat_lng_to_cell_string(
            ST_Y(NEW.location::geometry),
            ST_X(NEW.location::geometry),
            8
        );
        NEW.h3_9 = h3_lat_lng_to_cell_string(
            ST_Y(NEW.location::geometry),
            ST_X(NEW.location::geometry),
            9
        );
        NEW.h3_10 = h3_lat_lng_to_cell_string(
            ST_Y(NEW.location::geometry),
            ST_X(NEW.location::geometry),
            10
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create indexes for common spatial queries
CREATE INDEX IF NOT EXISTS idx_properties_h3_8 ON properties (h3_8);
CREATE INDEX IF NOT EXISTS idx_amenities_h3_8 ON amenities (h3_8);

-- Create materialized view for suburb-level aggregations
CREATE MATERIALIZED VIEW IF NOT EXISTS suburb_summary AS
SELECT
    s.code AS suburb_code,
    s.name AS suburb_name,
    s.province_code,
    s.population,
    s.avg_income,
    s.crime_index,
    COUNT(DISTINCT p.id) AS total_properties,
    AVG(p.erf_size_sq_m) AS avg_erf_size,
    AVG(p.floor_area_sq_m) AS avg_floor_area,
    AVG(p.bedrooms) AS avg_bedrooms,
    COUNT(DISTINCT a.id) AS total_amenities
FROM suburbs s
LEFT JOIN properties p ON p.suburb_code = s.code
LEFT JOIN amenities a ON a.suburb_code = s.code
GROUP BY s.code, s.name, s.province_code, s.population, s.avg_income, s.crime_index;

-- Refresh function for materialized views
CREATE OR REPLACE FUNCTION refresh_materialized_views()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY suburb_summary;
END;
$$ LANGUAGE plpgsql;
