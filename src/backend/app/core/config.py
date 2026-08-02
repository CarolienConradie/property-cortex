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

    capetown_valuation_url: str = "https://citymaps.capetown.gov.za/agsext/rest/services"
    capetown_gv2025_url: str = "https://web1.capetown.gov.za/web1/gv2025"
    capetown_property_info_url: str = (
        "https://citymaps.capetown.gov.za/agsext/rest/services"
        "/Search_Layers/Gen_Property_Info/MapServer"
    )
    capetown_land_admin_url: str = (
        "https://citymaps.capetown.gov.za/agsext/rest/services"
        "/Theme_Based/Land_Administration/MapServer"
    )
    capetown_property_layer_url: str = (
        "https://citymaps.capetown.gov.za/agsext/rest/services/Search_Layers/SL_RGDB_PRTY/MapServer"
    )
    property24_base_url: str = "https://www.property24.co.za"
    private_property_base_url: str = "https://www.privateproperty.co.za"
    census_datafirst_doi: str = "https://doi.org/10.25828/efbb-k295"
    datafirst_portal_url: str = "https://www.datafirst.uct.ac.za/dataportal/index.php/catalog/982"

    # RAG assistant LLM. Default is a free, local Ollama model; the assistant
    # gracefully falls back to a deterministic template answer when no LLM is
    # reachable, so no paid API key is ever required.
    llm_provider: str = Field("auto", alias="LLM_PROVIDER")  # auto | ollama | template
    ollama_base_url: str = Field("http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field("llama3.2", alias="OLLAMA_MODEL")
    llm_timeout_seconds: float = Field(30.0, alias="LLM_TIMEOUT_SECONDS")

    apify_api_token: str | None = Field(None, alias="APIFY_API_TOKEN")
    secret_key: str = Field("change-me-in-production", alias="SECRET_KEY")
    sentry_dsn: str | None = None
    log_level: str = "INFO"

    model_config = ConfigDict(env_file=".env", case_sensitive=False)


settings = Settings()
