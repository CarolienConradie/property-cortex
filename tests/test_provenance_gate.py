"""Synthetic rows must be untrainable.

Both published write-ups claim "a provenance filter that makes synthetic rows
untrainable". Until now the only test touching it asserted a string prefix:

    def test_source_tag_matches_training_provenance_gate():
        tag = ValuationRollPipeline(...).source_tag
        assert tag.startswith(REAL_VALUATION_SOURCE_PREFIX)

That checks a naming convention, not the filter. Nothing fed a synthetic row
through the loader to see whether it came out the other side. These tests do.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from app.infrastructure.db.models.property import Property, PropertyValuation
from app.infrastructure.ml.evaluation.harness import (
    COUNTRY_SOURCES,
    load_evaluation_frame,
)

# What a local demo generator writes. scripts/seed.py was removed in the
# 2026-08 cleanup, so this is the shape of the threat rather than a live one —
# which is exactly when a guarantee is worth pinning down.
SYNTHETIC_SOURCES = ["seed", "synthetic", "demo_data", "seed_script", "faker"]


def _sale(db_session, *, sg_code: str, source: str, price: str = "250000"):
    lon, lat = "-1.8904", "52.4862"
    prop = Property(
        id=uuid.uuid4(),
        sg_code_21=sg_code,
        country_code="GB",
        property_type="house",
        postcode="B1 1AA",
        latitude=Decimal(lat),
        longitude=Decimal(lon),
        location=f"SRID=4326;POINT({lon} {lat})",
        erf_size_sq_m=Decimal("300.00"),
        h3_8="8819518a8dfffff",
    )
    db_session.add(prop)
    db_session.flush()
    db_session.add(
        PropertyValuation(
            property_id=prop.id,
            valuation_date=date(2024, 6, 1),
            market_value=Decimal(price),
            source=source,
            category="BIRMINGHAM",
        )
    )
    db_session.commit()
    return prop


@pytest.mark.parametrize("source", SYNTHETIC_SOURCES)
def test_a_synthetic_source_never_reaches_the_training_frame(db_session, source):
    real = _sale(db_session, sg_code=f"GB-REAL-{source}", source="land_registry_complete")
    fake = _sale(db_session, sg_code=f"GB-FAKE-{source}", source=source)

    df = load_evaluation_frame(db_session, country="GB", max_rows=None)

    ids = set(df["property_id"].astype(str))
    assert str(real.id) in ids, "the real sale should be trainable"
    assert str(fake.id) not in ids, f"a {source!r} row reached the training frame"


def test_the_gate_is_a_prefix_match_not_a_substring_match(db_session):
    """
    `LIKE 'land_registry_%'` anchors at the start. A source that merely contains
    the real prefix must not pass — otherwise "fake_land_registry_rows" would.
    """
    # A real sale alongside, or excluding the sneaky one empties the frame and
    # the loader raises "No eligible rows" before the assertion is reached —
    # which is the gate working, but proves it for the wrong reason.
    real = _sale(db_session, sg_code="GB-SNEAKY-REAL", source="land_registry_complete")
    sneaky = _sale(db_session, sg_code="GB-SNEAKY", source="fake_land_registry_x")

    df = load_evaluation_frame(db_session, country="GB", max_rows=None)

    ids = set(df["property_id"].astype(str))
    assert str(real.id) in ids
    assert str(sneaky.id) not in ids


def test_every_country_declares_a_bounded_provenance_pattern():
    """
    A pattern of '%' would admit everything, including synthetic rows, while
    still looking like a filter.
    """
    assert COUNTRY_SOURCES, "at least one country must be modelled"
    for country, pattern in COUNTRY_SOURCES.items():
        assert pattern.endswith("%"), f"{country}: expected a prefix match"
        prefix = pattern[:-1]
        assert len(prefix) >= 5, f"{country}: {pattern!r} is too loose to be a gate"
        assert "%" not in prefix, f"{country}: {pattern!r} has a wildcard in the prefix"
