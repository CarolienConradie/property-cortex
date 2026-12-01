from enum import StrEnum

from pydantic import Field, PostgresDsn, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Deliberately recognisable, and deliberately refused outside development by
# the validator below. It used to be a plain default with nothing to stop a
# deployment using it, and docker-compose passed no SECRET_KEY at all, so
# `make deploy` signed every token with a string published in this repository.
DEFAULT_SECRET_KEY = "change-me-in-production"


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

    # OpenStreetMap extract for the amenity pipeline. Still South Africa's
    # Geofabrik file: the UK amenities in the database were imported from the
    # British extract, and re-pointing this is a one-line change when the
    # pipeline is next run.
    osm_pbf_path: str = "data/raw/osm/south-africa-latest.osm.pbf"
    geofabrik_url: str = "https://download.geofabrik.de/africa/south-africa-latest.osm.pbf"

    # RAG assistant LLM. Default is a free, local Ollama model; the assistant
    # gracefully falls back to a deterministic template answer when no LLM is
    # reachable, so no paid API key is ever required.
    llm_provider: str = Field("auto", alias="LLM_PROVIDER")  # auto | ollama | template
    ollama_base_url: str = Field("http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field("llama3.2", alias="OLLAMA_MODEL")
    llm_timeout_seconds: float = Field(30.0, alias="LLM_TIMEOUT_SECONDS")

    # Who may create an account, as a comma-separated list of email addresses.
    #
    # Empty by default, which means nobody. POST /api/v1/auth/register used to
    # create an account for any caller who could reach it — no invite, no
    # allowlist, no flag — so a deployment reachable from the internet handed
    # out accounts on request. This application is invite-only, and the default
    # has to be the closed one: a gate that is open until someone remembers to
    # shut it is not a gate.
    registration_allowlist: str = Field("", alias="REGISTRATION_ALLOWLIST")

    secret_key: str = Field(DEFAULT_SECRET_KEY, alias="SECRET_KEY")
    sentry_dsn: str | None = None
    log_level: str = "INFO"

    @property
    def invited_emails(self) -> frozenset[str]:
        """The allowlist as a set, lowercased and stripped. Empty means closed."""
        return frozenset(
            entry.strip().lower()
            for entry in self.registration_allowlist.split(",")
            if entry.strip()
        )

    # SettingsConfigDict, not ConfigDict: pydantic-settings reads its own keys
    # (env_file, case_sensitive) from this, and ConfigDict is the plain-model
    # type that does not declare them.
    # extra="ignore" so that removing a setting here does not break a developer
    # whose .env still names it. Pydantic's default is to reject unknown keys,
    # which turned "we deleted some dead South African config" into a refusal
    # to start.
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    @model_validator(mode="after")
    def _refuse_unsafe_production_settings(self):
        """Fail at startup rather than issue tokens anyone can forge."""
        if self.environment is not Environment.DEVELOPMENT:
            if self.secret_key == DEFAULT_SECRET_KEY:
                raise ValueError(
                    f"SECRET_KEY is still the built-in default in "
                    f"environment={self.environment.value}. Set SECRET_KEY to a "
                    f"random value — anything else signs tokens with a key that "
                    f"is published in this repository."
                )
            if self.debug:
                raise ValueError(
                    f"debug is enabled in environment={self.environment.value}. "
                    f"Set DEBUG=false; debug responses leak internals."
                )
        return self


settings = Settings()
