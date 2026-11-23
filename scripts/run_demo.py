"""
Reproduce this project's central claim in about a minute, on real data.

The claim is that a property model's apparent accuracy depends mostly on how the
data is divided, and until now checking it required PostgreSQL, a 5.5 GB
national download, an ONSPD download and an ingest measured in hours. This loads
the 24,180-sale extract committed at `data/demo/price_paid_demo.csv.gz` — every
row a genuine HM Land Registry transfer — and runs the same evaluation harness
the published figures come from.

    make demo

What it is not: it is not the published evaluation. The extract is three
districts rather than sixteen and 24,180 sales rather than 2,000,006, and it
carries none of the amenity, environment or building features, which the
ablation in the model card shows are worth roughly 0.3 of spatial-block R². So
the absolute scores here are lower than the published ones and are not
comparable to them. **The gap between the rows is the point**, and the gap is
what reproduces.

Everything runs against a database named `property_cortex_demo`, created and
dropped by this script. It refuses to run against anything whose name does not
end in `_demo`, because the obvious way to lose a 19 GB ingest is a demo script
that helpfully resets "the" database.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import logging
import sys
import time
import uuid
from pathlib import Path

import h3
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# stdout, not the default stderr: the progress lines and the results table
# have to stay in order when the run is piped or redirected.
logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
logger = logging.getLogger(__name__)

FIXTURE = Path("data/demo/price_paid_demo.csv.gz")
DEMO_DATABASE = "property_cortex_demo"
# Matches COUNTRY_SOURCES["GB"] = "land_registry_%", so the provenance gate that
# keeps synthetic rows out of training accepts these and the harness finds them.
SOURCE = "land_registry_demo"


class UnsafeDatabaseError(RuntimeError):
    """Raised when the demo is pointed at a database it must not reset."""


def assert_safe_to_reset(url: str) -> str:
    """
    Refuse any database that is not plainly a demo database.

    This script drops and recreates its target. The development database holds a
    29.6m-row ingest that takes hours to rebuild and sits on the same server
    under a name one word away, so the check is on the name rather than on the
    caller remembering.
    """
    name = url.rsplit("/", 1)[-1].split("?")[0]
    if not name.endswith("_demo"):
        raise UnsafeDatabaseError(
            f"refusing to reset {name!r}: the demo only runs against a database "
            f"whose name ends in '_demo'. Pass --database-url pointing at "
            f"{DEMO_DATABASE}, or leave it unset."
        )
    return name


def admin_url(url: str) -> str:
    """The `postgres` maintenance database on the same server."""
    return url.rsplit("/", 1)[0] + "/postgres"


def _admin(url: str, *statements: str) -> str:
    """Run maintenance statements against the server, outside any transaction."""
    name = assert_safe_to_reset(url)
    engine = create_engine(admin_url(url), isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :name AND pid <> pg_backend_pid()"
            ),
            {"name": name},
        )
        for statement in statements:
            connection.execute(text(statement.format(name=name)))
    engine.dispose()
    return name


def reset_database(url: str) -> None:
    name = _admin(url, 'DROP DATABASE IF EXISTS "{name}"', 'CREATE DATABASE "{name}"')
    logger.info("  created %s", name)


def drop_database(url: str) -> None:
    name = _admin(url, 'DROP DATABASE IF EXISTS "{name}"')
    logger.info("Dropped %s. Pass --keep to retain it next time.", name)


def migrate(url: str) -> None:
    # Imported here rather than at module scope: alembic pulls in its own
    # logging configuration, and the only caller is this one function.
    from alembic.config import Config  # noqa: PLC0415

    from alembic import command  # noqa: PLC0415

    config = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    config.set_main_option("script_location", "alembic")
    config.set_main_option("sqlalchemy.url", url)
    # Twenty-five "Running upgrade" lines are the loudest thing in a run that is
    # meant to be readable. alembic/env.py calls fileConfig() on the ini, which
    # resets any level set here, so the ini is withheld instead — every option
    # this needs is set above. A failing migration still raises.
    config.config_file_name = None
    logging.getLogger("alembic").setLevel(logging.WARNING)
    command.upgrade(config, "head")


def load_fixture(session, fixture: Path) -> tuple[int, int]:
    """
    Insert the extract as properties, sales and Price Paid attributes.

    Sales are grouped by `address_id` so repeat sales at one dwelling collapse to
    a single property, exactly as the bulk loader's postcode|PAON|SAON key does
    on the full file. H3 cells are derived here rather than stored, which keeps
    the committed file smaller and proves the coordinates are real enough to
    index.
    """
    with gzip.open(fixture, "rt", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    properties: dict[str, dict] = {}
    for row in rows:
        key = row["address_id"]
        if key not in properties:
            latitude, longitude = float(row["latitude"]), float(row["longitude"])
            properties[key] = {
                "id": str(uuid.uuid4()),
                "sg_code_21": f"GB-demo-{key}",
                "property_type": row["property_type"],
                "latitude": latitude,
                "longitude": longitude,
                "h3_8": h3.latlng_to_cell(latitude, longitude, 8),
                "h3_9": h3.latlng_to_cell(latitude, longitude, 9),
                "h3_10": h3.latlng_to_cell(latitude, longitude, 10),
                "postcode": row["postcode"],
            }

    session.execute(
        text(
            """
            INSERT INTO properties (
                id, sg_code_21, property_type, latitude, longitude, location,
                h3_8, h3_9, h3_10, country_code, postcode, location_accuracy
            ) VALUES (
                :id, :sg_code_21, :property_type, :latitude, :longitude,
                ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326),
                :h3_8, :h3_9, :h3_10, 'GB', :postcode, 'postcode_centroid'
            )
            """
        ),
        list(properties.values()),
    )

    sales = [
        {
            "id": str(uuid.uuid4()),
            "property_id": properties[row["address_id"]]["id"],
            "valuation_date": row["sale_date"],
            "market_value": int(row["price"]),
            "source": SOURCE,
            # UK rows carry the district here; the harness reads the region from
            # `category` for GB, so cross-district folds depend on it.
            "category": row["district"],
        }
        for row in rows
    ]
    session.execute(
        text(
            """
            INSERT INTO property_valuations (
                id, property_id, valuation_date, market_value, source, category
            ) VALUES (
                :id, :property_id, :valuation_date, :market_value, :source, :category
            )
            """
        ),
        sales,
    )

    # A sale the Price Paid backfill could not match carries no attributes row at
    # all in the real database — the columns are NOT NULL — and the harness reads
    # the resulting NULL as build form "unknown". Skipping them here reproduces
    # that rather than inventing a value for them.
    attributes = [
        {
            "valuation_id": sale["id"],
            "build_form": row["build_form"],
            "tenure": row["tenure"],
            "new_build": bool(int(row["new_build"])),
        }
        for sale, row in zip(sales, rows, strict=True)
        if row["build_form"] and row["tenure"] and row["new_build"] != ""
    ]
    session.execute(
        text(
            """
            INSERT INTO price_paid_attributes (valuation_id, build_form, tenure, new_build)
            VALUES (:valuation_id, :build_form, :tenure, :new_build)
            """
        ),
        attributes,
    )
    session.commit()
    return len(properties), len(sales)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument(
        "--database-url",
        default=(
            f"postgresql+psycopg://property_cortex:property_cortex@localhost:5432/{DEMO_DATABASE}"
        ),
    )
    parser.add_argument("--splits", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--keep",
        action="store_true",
        help="leave the demo database in place afterwards for poking at",
    )
    args = parser.parse_args()

    if not args.fixture.exists():
        raise SystemExit(f"{args.fixture} not found")

    started = time.time()
    logger.info("Property Cortex — reproducing the evaluation on a real extract\n")

    logger.info("1/4 resetting %s", args.database_url.rsplit("/", 1)[-1])
    reset_database(args.database_url)

    logger.info("2/4 running migrations")
    migrate(args.database_url)

    logger.info("3/4 loading %s", args.fixture)
    engine = create_engine(args.database_url)
    session = sessionmaker(bind=engine)()
    n_properties, n_sales = load_fixture(session, args.fixture)
    logger.info("  %d sales at %d addresses", n_sales, n_properties)

    logger.info("4/4 evaluating (this is the slow part)\n")
    from app.infrastructure.ml.evaluation.harness import load_evaluation_frame, run_evaluation

    frame = load_evaluation_frame(session, country="GB", max_rows=None)
    report, _ = run_evaluation(session, n_splits=args.splits, df=frame, country="GB")
    results = report.to_frame()

    model = results[results["model"] == "lightgbm"].set_index("strategy")
    leaky = results[results["model"] == "lightgbm_leaky_features"].set_index("strategy")
    baseline = results[results["model"] == "baseline_cell_median"].set_index("strategy")

    print()
    print(f"{'Evaluation':<42}{'R²':>9}{'Median error':>15}")
    print("-" * 66)
    if "random_kfold" in leaky.index:
        row = leaky.loc["random_kfold"]
        print(f"{'Leaky features + random k-fold':<42}{row.r2:>9.3f}{row.median_ape:>14.0%}")
    labels = {
        "random_kfold": "Correct features + random k-fold",
        "spatial_block": "Correct features + spatial blocks",
        "cross_town": "Correct features + cross-district",
        "temporal": "Correct features + temporal",
    }
    for strategy, label in labels.items():
        if strategy in model.index:
            row = model.loc[strategy]
            print(f"{label:<42}{row.r2:>9.3f}{row.median_ape:>14.0%}")
    print("-" * 66)
    for strategy in ("random_kfold", "spatial_block"):
        if strategy in baseline.index:
            row = baseline.loc[strategy]
            print(f"{'  baseline (H3 cell median), ' + strategy:<42}{row.r2:>9.3f}", end="")
            print(f"{row.median_ape:>14.0%}")

    if {"random_kfold", "spatial_block"} <= set(model.index):
        gap = model.loc["random_kfold"].r2 - model.loc["spatial_block"].r2
        print()
        print(f"The illusion: {gap:.3f} of R² evaporates when whole neighbourhoods are held out.")
        print("Same model, same features, same rows. Only the split changed.")

    print()
    print("Read with care:")
    print("  · 3 districts and 24,180 sales, against 16 and 2,000,006 published.")
    print("  · No amenity, environment or building features — worth ~0.3 of")
    print("    spatial-block R² in the model card's ablation. Absolute scores here")
    print("    are lower than the published ones and are not comparable to them.")
    print("  · Cross-district has 3 folds here rather than 16.")
    print(f"\nDone in {time.time() - started:.0f}s.")

    session.close()
    engine.dispose()
    if not args.keep:
        drop_database(args.database_url)


if __name__ == "__main__":
    main()
