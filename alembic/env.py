from logging.config import fileConfig

# `models` is imported for its side effect: importing it is what registers every
# table on Base.metadata. Without it `target_metadata` below is an EMPTY
# MetaData, and autogenerate compares the live database against nothing — so
# `alembic revision --autogenerate` produced a migration that dropped every
# table in the schema, and `alembic check` reported the entire database as
# drift. Both were silently wrong rather than noisily broken.
import app.infrastructure.db.models  # noqa: F401
from app.infrastructure.db.base import Base
from sqlalchemy import engine_from_config, pool

from alembic import context

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Tables that are deliberately not modelled: derived artifacts and bulk
# reference data, built by scripts and by migration 019. Autogenerate must not
# offer to drop them just because no SQLAlchemy model describes them.
UNMODELLED_TABLES = {
    "spatial_ref_sys",  # PostGIS
    "postcode_lookup",
    "property_environment_features",
    "h3_elevation",
    "h3_amenity_features",
    "property_amenity_features",
    "property_amenity_exact",
    "feature_store",
    "coastline",
    # scripts/build_coverage_summary.py
    "coverage_by_region",
    "coverage_by_type",
    "alembic_version",
}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "table" and name in UNMODELLED_TABLES)


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        include_object=include_object,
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
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
