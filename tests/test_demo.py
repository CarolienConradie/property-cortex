"""
The committed extract, and the guard that stops the demo eating the real data.

Two risky parts. The first is the guard: `run_demo` drops and recreates its
target database, the development database sits on the same server under a name
one word away, and rebuilding it is a multi-hour ingest. A check that lives only
in a default argument is not a check.

The second is the extract itself. It is committed, so nothing re-derives it on
the way past — if a column is silently dropped or a district vanishes, the demo
keeps running and quietly stops demonstrating what it claims to.
"""

from __future__ import annotations

import csv
import gzip
from pathlib import Path

import pytest

from scripts.run_demo import UnsafeDatabaseError, assert_safe_to_reset

FIXTURE = Path(__file__).resolve().parent.parent / "data/demo/price_paid_demo.csv.gz"

EXPECTED_COLUMNS = [
    "address_id",
    "district",
    "postcode",
    "latitude",
    "longitude",
    "sale_date",
    "price",
    "property_type",
    "build_form",
    "tenure",
    "new_build",
]


@pytest.fixture(scope="module")
def rows():
    with gzip.open(FIXTURE, "rt", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# ------------------------------------------------------------- the guard


def test_the_development_database_is_refused():
    """
    The failure this exists to prevent, named exactly. `property_cortex` holds a
    29.6m-row ingest; `property_cortex_demo` is one word away.
    """
    with pytest.raises(UnsafeDatabaseError, match="property_cortex"):
        assert_safe_to_reset("postgresql+psycopg://u:p@localhost:5432/property_cortex")


def test_the_test_database_is_refused_too():
    """The suite's own database is not a demo database either."""
    with pytest.raises(UnsafeDatabaseError):
        assert_safe_to_reset("postgresql+psycopg://u:p@localhost:5432/property_cortex_test")


def test_a_demo_database_is_allowed():
    url = "postgresql+psycopg://u:p@localhost:5432/property_cortex_demo"

    assert assert_safe_to_reset(url) == "property_cortex_demo"


def test_query_parameters_do_not_smuggle_a_name_past_the_guard():
    """`...?options=-csearch_path=x` must not make a real name look like a demo one."""
    with pytest.raises(UnsafeDatabaseError):
        assert_safe_to_reset(
            "postgresql+psycopg://u:p@h:5432/property_cortex?application_name=_demo"
        )


def test_a_name_merely_containing_demo_is_refused():
    """`endswith`, not `in`: `demo_property_cortex` is not a demo database."""
    with pytest.raises(UnsafeDatabaseError):
        assert_safe_to_reset("postgresql+psycopg://u:p@h:5432/demo_property_cortex")


# ------------------------------------------------------------ the extract


def test_the_extract_is_present_and_small_enough_to_commit():
    """
    Under pre-commit's 500 KB large-file limit, with headroom. If a rebuild
    pushes it over, the fix is a smaller sample rather than a larger limit.
    """
    assert FIXTURE.exists()
    assert FIXTURE.stat().st_size < 500 * 1024


def test_the_columns_are_the_ones_the_loader_reads(rows):
    assert list(rows[0]) == EXPECTED_COLUMNS


def test_it_spans_three_districts_and_enough_years_for_a_temporal_split(rows):
    districts = {row["district"] for row in rows}
    years = {row["sale_date"][:4] for row in rows}

    assert districts == {"blackpool", "york", "cornwall"}
    # Five temporal folds need six distinct years; there are far more.
    assert len(years) >= 6
    assert "2026" not in years, "the partial year must not be in the extract"


def test_every_row_carries_a_real_price_and_a_real_place(rows):
    for row in rows:
        assert int(row["price"]) > 0
        # England and Wales, roughly: no row should have drifted outside.
        assert 49.8 < float(row["latitude"]) < 55.9
        assert -6.5 < float(row["longitude"]) < 2.0
        assert row["postcode"]


def test_the_build_form_the_loader_once_discarded_is_present(rows):
    """
    The feature worth 0.09-0.10 of spatial-block R². An extract without it would
    demonstrate a weaker model than the one the project describes.
    """
    forms = {row["build_form"] for row in rows}

    assert {"detached", "semi_detached", "terraced", "flat"} <= forms


def test_repeat_sales_at_one_address_share_an_address_id(rows):
    """
    What `address_id` is for: thirty years of sales at one dwelling must collapse
    to one property, as the bulk loader's postcode|PAON|SAON key does. If every
    sale had its own id the demo would invent properties.
    """
    addresses = {row["address_id"] for row in rows}

    assert len(addresses) < len(rows), "no repeat sales — address grouping is not working"


def test_the_prices_span_a_real_market(rows):
    """Three districts were chosen for contrast; a flat extract proves nothing."""
    by_district: dict[str, list[int]] = {}
    for row in rows:
        by_district.setdefault(row["district"], []).append(int(row["price"]))

    medians = {}
    for district, prices in by_district.items():
        prices.sort()
        medians[district] = prices[len(prices) // 2]

    assert medians["cornwall"] > medians["blackpool"] * 1.5, medians
