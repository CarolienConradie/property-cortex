from enum import StrEnum

from pydantic import ConfigDict, Field, PostgresDsn
from pydantic_settings import BaseSettings


class Environment(StrEnum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    app_name: str = "Property Cortex"
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = True

    database_url: PostgresDsn = Field(
        "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex",
        alias="DATABASE_URL",
    )
    redis_url: str = Field("redis://localhost:6379/0", alias="REDIS_URL")
    duckdb_path: str = "data/analytics.duckdb"

    mlflow_tracking_uri: str = Field("http://localhost:5000", alias="MLFLOW_TRACKING_URI")

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8000"]

    osm_pbf_path: str = "data/raw/osm/south-africa-latest.osm.pbf"
    geofabrik_url: str = "https://download.geofabrik.de/africa/south-africa-latest.osm.pbf"

    sarb_api_base_url: str = "https://custom.resbank.co.za/SarbWebApi"

    stats_sa_data_path: str = "data/raw/statssa"

    saps_data_url: str = "https://www.saps.gov.za/services/downloads"

    capetown_valuation_url: str = "https://citymaps.capetown.gov.za/agsext1/rest/services"
    joburg_valuation_url: str = (
        "https://maps.joburg.org.za/arcgis/rest/services/Valuation_Roll/FeatureServer"
    )
    tshwane_valuation_url: str = (
        "https://webmaps.tshwane.gov.za/arcgis/rest/services/Valuation/FeatureServer"
    )
    durban_valuation_url: str = (
        "https://gis.durban.gov.za/arcgis/rest/services/Property/ValuationRoll/FeatureServer"
    )
    nmb_valuation_url: str = (
        "https://gis.nelsonmandelabay.gov.za/arcgis/rest/services/Valuation_Roll/FeatureServer"
    )

    secret_key: str = Field("change-me-in-production", alias="SECRET_KEY")
    sentry_dsn: str | None = None
    log_level: str = "INFO"

    model_config = ConfigDict(env_file=".env", case_sensitive=False)


settings = Settings()
