from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.infrastructure.db.base import Base
from app.infrastructure.db.models.property import Property, PropertySale, PropertyValuation, RentalListing
from app.infrastructure.db.models.geography import Province, Municipality, Suburb, Street
from app.infrastructure.db.models.amenity import Amenity, Road, PublicTransportStop
from app.infrastructure.db.models.analytics import CrimeRecord, EconomicIndicator, MLPrediction, NeighbourhoodCluster, InvestmentScore, CensusData
from app.infrastructure.db.models.data_quality import DataQualityRun, DataQualityExpectationResult
from app.infrastructure.db.models.rag import DocumentEmbedding

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
