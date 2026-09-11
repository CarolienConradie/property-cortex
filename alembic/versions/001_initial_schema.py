"""Initial schema: extensions + all tables

Revision ID: 001
Revises:
Create Date: 2026-07-29

"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Only what is used. This list also asked for postgis_topology, h3, pg_trgm
    # and uuid-ossp, and nothing in the codebase touches any of them: H3 indexing
    # is done by the Python `h3` library writing varchar columns, there is no
    # trigram index anywhere, and primary keys use gen_random_uuid(), which is
    # built into Postgres 13+.
    #
    # They were not free. `h3` is the reason infra/postgres/Dockerfile installs
    # postgresql-16-h3, and requiring it meant a fresh database could only be
    # built on an image carrying a third-party extension for a feature nobody
    # uses. Removing them here is a relaxation: a database that already has them
    # is unaffected, and one built from scratch now needs less.
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # osm_import runs osm2pgsql with --hstore; it created this itself at runtime.
    op.execute("CREATE EXTENSION IF NOT EXISTS hstore")

    op.create_table(
        "provinces",
        sa.Column("code", sa.String(2), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("geometry", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326)),
        sa.Column("area_sq_km", sa.Float),
        sa.Column("population", sa.Integer),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "municipalities",
        sa.Column("code", sa.String(10), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("province_code", sa.String(2), sa.ForeignKey("provinces.code")),
        sa.Column("municipality_type", sa.String(50)),
        sa.Column("geometry", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326)),
        sa.Column("area_sq_km", sa.Float),
        sa.Column("population", sa.Integer),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "suburbs",
        sa.Column("code", sa.String(20), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("municipality_code", sa.String(10), sa.ForeignKey("municipalities.code")),
        sa.Column("province_code", sa.String(2), sa.ForeignKey("provinces.code")),
        sa.Column("geometry", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326)),
        sa.Column("population", sa.Integer),
        sa.Column("avg_income", sa.Float),
        sa.Column("crime_index", sa.Float),
        sa.Column("walk_score", sa.Float),
        sa.Column("transit_score", sa.Float),
        sa.Column("h3_8_indexes", postgresql.ARRAY(sa.String)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_suburbs_name", "suburbs", ["name"])
    op.execute("CREATE INDEX IF NOT EXISTS idx_suburbs_geom ON suburbs USING GIST (geometry)")

    op.create_table(
        "streets",
        sa.Column("code", sa.String(50), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code")),
        sa.Column("geometry", geoalchemy2.Geometry("LINESTRING", srid=4326)),
        sa.Column("h3_8_indexes", postgresql.ARRAY(sa.String)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_streets_suburb_code", "streets", ["suburb_code"])
    op.execute("CREATE INDEX idx_streets_geom ON streets USING GIST (geometry)")

    op.create_table(
        "properties",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("sg_code_21", sa.String(21), nullable=False, unique=True),
        sa.Column("street_code", sa.String(50), sa.ForeignKey("streets.code")),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code")),
        sa.Column("property_type", sa.String(50), nullable=False),
        sa.Column("erf_number", sa.String(50)),
        sa.Column("portion", sa.String(10)),
        sa.Column("latitude", sa.Numeric(10, 7), nullable=False),
        sa.Column("longitude", sa.Numeric(10, 7), nullable=False),
        sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326), nullable=False),
        sa.Column("h3_8", sa.String(20)),
        sa.Column("h3_9", sa.String(20)),
        sa.Column("h3_10", sa.String(20)),
        sa.Column("erf_size_sq_m", sa.Numeric(10, 2)),
        sa.Column("floor_area_sq_m", sa.Numeric(10, 2)),
        sa.Column("bedrooms", sa.Integer),
        sa.Column("bathrooms", sa.Integer),
        sa.Column("parking", sa.Integer),
        sa.Column("garage", sa.Integer),
        sa.Column("has_pool", sa.Boolean),
        sa.Column("has_security", sa.Boolean),
        sa.Column("has_fibre", sa.Boolean),
        sa.Column("has_solar", sa.Boolean),
        sa.Column("has_inverter", sa.Boolean),
        sa.Column("has_borehole", sa.Boolean),
        sa.Column("is_estate", sa.Boolean),
        sa.Column("zoning", sa.String(50)),
        sa.Column("year_built", sa.Integer),
        sa.Column("condition", sa.String(50)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_properties_sg_code", "properties", ["sg_code_21"], unique=True)
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_properties_location ON properties USING GIST (location)"
    )
    op.create_index("idx_properties_h3_8", "properties", ["h3_8"])
    op.create_index("idx_properties_type", "properties", ["property_type"])

    op.create_table(
        "property_sales",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("properties.id")),
        sa.Column("sale_date", sa.Date, nullable=False),
        sa.Column("sale_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("deed_number", sa.String(50)),
        sa.Column("buyer_type", sa.String(50)),
        sa.Column("seller_type", sa.String(50)),
        sa.Column("source", sa.String(50)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_sales_property_id", "property_sales", ["property_id"])
    op.create_index("idx_sales_date", "property_sales", ["sale_date"])

    op.create_table(
        "property_valuations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("properties.id")),
        sa.Column("valuation_date", sa.Date, nullable=False),
        sa.Column("market_value", sa.Numeric(14, 2), nullable=False),
        sa.Column("source", sa.String(50)),
        sa.Column("roll_year", sa.Integer),
        sa.Column("category", sa.String(50)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_valuations_property_id", "property_valuations", ["property_id"])
    op.create_index("idx_valuations_date", "property_valuations", ["valuation_date"])

    op.create_table(
        "rental_listings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("properties.id")),
        sa.Column("monthly_rent", sa.Numeric(10, 2), nullable=False),
        sa.Column("listing_date", sa.Date),
        sa.Column("source", sa.String(50)),
        sa.Column("is_active", sa.Boolean, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_rental_property_id", "rental_listings", ["property_id"])
    op.create_index("idx_rental_date", "rental_listings", ["listing_date"])

    op.create_table(
        "amenities",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("osm_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("amenity_type", sa.String(100), nullable=False),
        sa.Column("name", sa.String(255)),
        sa.Column("latitude", sa.Numeric(10, 7)),
        sa.Column("longitude", sa.Numeric(10, 7)),
        sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326)),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code")),
        sa.Column("h3_8", sa.String(20)),
        sa.Column("category", sa.String(50)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_amenities_type", "amenities", ["amenity_type"])
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_amenities_location ON amenities USING GIST (location)"
    )
    op.create_index("idx_amenities_osm_id", "amenities", ["osm_id"], unique=True)

    op.create_table(
        "roads",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("osm_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("name", sa.String(255)),
        sa.Column("road_type", sa.String(50), nullable=False),
        sa.Column("geometry", geoalchemy2.Geometry("LINESTRING", srid=4326)),
        sa.Column("surface", sa.String(50)),
        sa.Column("speed_limit", sa.Integer),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_roads_type", "roads", ["road_type"])
    op.execute("CREATE INDEX IF NOT EXISTS idx_roads_geometry ON roads USING GIST (geometry)")
    op.create_index("idx_roads_osm_id", "roads", ["osm_id"], unique=True)

    op.create_table(
        "public_transport_stops",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("osm_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("name", sa.String(255)),
        sa.Column("stop_type", sa.String(50), nullable=False),
        sa.Column("latitude", sa.Numeric(10, 7)),
        sa.Column("longitude", sa.Numeric(10, 7)),
        sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326)),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code")),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_transport_stop_type", "public_transport_stops", ["stop_type"])
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_transport_stop_location ON public_transport_stops USING GIST (location)"
    )
    op.create_index("idx_transport_osm_id", "public_transport_stops", ["osm_id"], unique=True)

    op.create_table(
        "crime_records",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("police_station", sa.String(200), nullable=False),
        sa.Column("police_station_code", sa.String(20)),
        sa.Column("crime_category", sa.String(100), nullable=False),
        sa.Column("incident_count", sa.Integer, nullable=False),
        sa.Column("year", sa.Integer, nullable=False),
        sa.Column("quarter", sa.Integer),
        sa.Column("month", sa.Integer),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code")),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_crime_station", "crime_records", ["police_station"])
    op.create_index("idx_crime_category", "crime_records", ["crime_category"])
    op.create_index("idx_crime_year", "crime_records", ["year"])
    op.create_index("idx_crime_suburb", "crime_records", ["suburb_code"])

    op.create_table(
        "economic_indicators",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("indicator_code", sa.String(50)),
        sa.Column("indicator_name", sa.String(200)),
        sa.Column("value", sa.Numeric(14, 2)),
        sa.Column("date", sa.Date),
        sa.Column("frequency", sa.String(20)),
        sa.Column("source", sa.String(50)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_economic_code", "economic_indicators", ["indicator_code"])
    op.create_index("idx_economic_date", "economic_indicators", ["date"])

    op.create_table(
        "ml_predictions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("properties.id")),
        sa.Column("model_name", sa.String(100)),
        sa.Column("prediction_type", sa.String(50)),
        sa.Column("prediction_value", sa.Numeric(14, 2)),
        sa.Column("lower_bound", sa.Numeric(14, 2)),
        sa.Column("upper_bound", sa.Numeric(14, 2)),
        sa.Column("confidence_level", sa.Float),
        sa.Column("features_json", sa.JSON),
        sa.Column("shap_values", sa.JSON),
        sa.Column("shap_base_value", sa.Float),
        sa.Column("feature_importance", sa.JSON),
        sa.Column("prediction_date", sa.Date),
        sa.Column("model_version", sa.String(50)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_ml_property_id", "ml_predictions", ["property_id"])
    op.create_index("idx_ml_model_name", "ml_predictions", ["model_name"])
    op.create_index("idx_ml_prediction_type", "ml_predictions", ["prediction_type"])
    op.create_index("idx_ml_prediction_date", "ml_predictions", ["prediction_date"])

    op.create_table(
        "neighbourhood_clusters",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("cluster_id", sa.Integer),
        sa.Column("cluster_name", sa.String(100)),
        sa.Column("cluster_description", sa.Text),
        sa.Column("centroid_lat", sa.Numeric(10, 7)),
        sa.Column("centroid_lon", sa.Numeric(10, 7)),
        sa.Column("suburbs", sa.JSON),
        sa.Column("characteristics", sa.JSON),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "investment_scores",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("properties.id")),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code")),
        sa.Column("score", sa.Integer),
        sa.Column("score_components", sa.JSON),
        sa.Column("recommendation", sa.String(50)),
        sa.Column("explanation", sa.Text),
        sa.Column("calculated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_investment_property_id", "investment_scores", ["property_id"])
    op.create_index("idx_investment_suburb", "investment_scores", ["suburb_code"])

    op.create_table(
        "census_data",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("ward_code", sa.String(10)),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code")),
        sa.Column("municipality_code", sa.String(10)),
        sa.Column("province_code", sa.String(2)),
        sa.Column("total_population", sa.Integer),
        sa.Column("household_count", sa.Integer),
        sa.Column("population_density", sa.Float),
        sa.Column("median_age", sa.Float),
        sa.Column("female_pct", sa.Float),
        sa.Column("male_pct", sa.Float),
        sa.Column("employed_pct", sa.Float),
        sa.Column("unemployed_pct", sa.Float),
        sa.Column("no_schooling_pct", sa.Float),
        sa.Column("matric_pct", sa.Float),
        sa.Column("higher_edu_pct", sa.Float),
        sa.Column("formal_dwelling_pct", sa.Float),
        sa.Column("informal_dwelling_pct", sa.Float),
        sa.Column("piped_water_pct", sa.Float),
        sa.Column("flush_toilet_pct", sa.Float),
        sa.Column("electricity_pct", sa.Float),
        sa.Column("avg_household_income", sa.Float),
        sa.Column("median_household_income", sa.Float),
        sa.Column("census_year", sa.Integer),
        sa.Column("source", sa.String(100)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_census_ward", "census_data", ["ward_code"])
    op.create_index("idx_census_suburb", "census_data", ["suburb_code"])
    op.create_index("idx_census_year", "census_data", ["census_year"])
    op.create_index(
        "idx_census_ward_year", "census_data", ["ward_code", "census_year"], unique=True
    )

    op.create_table(
        "document_embeddings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("source_type", sa.String(50)),
        sa.Column("source_id", sa.String(100)),
        sa.Column("content", sa.Text),
        sa.Column("embedding", postgresql.ARRAY(sa.Float)),
        sa.Column("metadata_json", sa.Text),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index(
        "idx_doc_embeddings_source", "document_embeddings", ["source_type", "source_id"]
    )
    op.create_index("idx_doc_embeddings_type", "document_embeddings", ["source_type"])

    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION auto_generate_h3()
        RETURNS TRIGGER AS $$
        BEGIN
            IF NEW.location IS NOT NULL THEN
                NEW.h3_8 = h3_lat_lng_to_cell_string(ST_Y(NEW.location::geometry), ST_X(NEW.location::geometry), 8);
                NEW.h3_9 = h3_lat_lng_to_cell_string(ST_Y(NEW.location::geometry), ST_X(NEW.location::geometry), 9);
                NEW.h3_10 = h3_lat_lng_to_cell_string(ST_Y(NEW.location::geometry), ST_X(NEW.location::geometry), 10);
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
    """
    )


def downgrade() -> None:
    op.drop_table("document_embeddings")
    op.drop_table("census_data")
    op.drop_table("investment_scores")
    op.drop_table("neighbourhood_clusters")
    op.drop_table("ml_predictions")
    op.drop_table("economic_indicators")
    op.drop_table("crime_records")
    op.drop_table("public_transport_stops")
    op.drop_table("roads")
    op.drop_table("amenities")
    op.drop_table("rental_listings")
    op.drop_table("property_valuations")
    op.drop_table("property_sales")
    op.drop_table("properties")
    op.drop_table("streets")
    op.drop_table("suburbs")
    op.drop_table("municipalities")
    op.drop_table("provinces")
