import importlib.util
import re
import sys
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from app.infrastructure.ml.evaluation import harness

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def _load(name):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _frame(country):
    n = 4
    df = pd.DataFrame(
        {
            "country_code": [country] * n,
            "build_form": ["detached", "flat", "terraced", "unknown"],
            "tenure": ["freehold", "leasehold", "freehold", "unknown"],
            "new_build": [0.0, 1.0, 0.0, np.nan],
            "property_type": ["house"] * n,
            "category": ["leeds"] * n,
            "municipality": ["leeds"] * n,
            "use_class": ["unspecified"] * n,
            "development": ["unknown"] * n,
        }
    )
    for column in harness.NUMERIC_FEATURES:
        df[column] = 1.0
    return df


def test_uk_rows_get_the_price_paid_features():
    columns = harness._design_matrix(_frame("GB"), None).columns
    assert {"build_form", "tenure", "new_build"} <= set(columns)


def test_south_african_rows_never_get_them():
    """A constant column would still perturb the ZA model: LightGBM samples columns."""
    columns = harness._design_matrix(_frame("ZA"), None).columns
    assert not {"build_form", "tenure", "new_build"} & set(columns)


def test_a_frame_without_the_columns_is_unaffected():
    """The served ZA model's single-row frames carry no Price Paid columns at all."""
    frame = _frame("GB").drop(columns=["build_form", "tenure", "new_build"])
    assert "build_form" not in harness._design_matrix(frame, None).columns


def test_the_switch_turns_them_off(monkeypatch):
    monkeypatch.setattr(harness, "PRICE_PAID_FEATURES_ENABLED", False)
    assert "build_form" not in harness._design_matrix(_frame("GB"), None).columns


def _normalise(sql):
    return re.sub(r"\s+", "", sql)


def test_the_backfill_builds_the_address_key_exactly_as_the_loader_does():
    """A one-character difference would match no sale and store nothing, silently."""
    loader = _load("load_price_paid_bulk")
    backfill = _load("backfill_price_paid_attributes")
    assert _normalise(loader.ADDRESS_KEY) in _normalise(backfill.ATTRIBUTES_INSERT)


def test_the_attribute_insert_matches_a_sale_and_maps_its_codes(db_session):
    from app.infrastructure.db.models.property import Property, PropertyValuation
    from sqlalchemy import text

    backfill = _load("backfill_price_paid_attributes")
    postcode, paon, saon = "LS1 4AP", "12", "FLAT 3"
    key = db_session.execute(
        text("SELECT 'GB-' || md5(upper(:pc) || '|' || upper(:paon) || '|' || upper(:saon))"),
        {"pc": postcode, "paon": paon, "saon": saon},
    ).scalar()
    prop = Property(
        id=uuid.uuid4(),
        sg_code_21=key,
        country_code="GB",
        property_type="apartment",
        latitude=Decimal("53.8"),
        longitude=Decimal("-1.55"),
        location="SRID=4326;POINT(-1.55 53.8)",
    )
    db_session.add(prop)
    db_session.flush()
    sale = PropertyValuation(
        property_id=prop.id,
        valuation_date=date(2019, 6, 14),
        market_value=Decimal("185000"),
        source="land_registry_complete",
    )
    other = PropertyValuation(
        property_id=prop.id,
        valuation_date=date(2021, 1, 4),
        market_value=Decimal("199000"),
        source="land_registry_complete",
    )
    db_session.add_all([sale, other])
    db_session.flush()

    db_session.execute(text("DROP TABLE IF EXISTS pp_stage"))
    db_session.execute(text(backfill.STAGE_DDL.replace("UNLOGGED ", "TEMP ")))
    db_session.execute(
        text(
            """
            INSERT INTO pp_stage VALUES
              ('{A}', 185000, '2019-06-14 00:00', :pc, 'F', 'Y', 'L', :paon, :saon,
               '', '', 'LEEDS', 'LEEDS', 'WEST YORKSHIRE', 'A', 'A'),
              -- right address, wrong price: must not match the second sale
              ('{B}', 1, '2021-01-04 00:00', :pc, 'D', 'N', 'F', :paon, :saon,
               '', '', 'LEEDS', 'LEEDS', 'WEST YORKSHIRE', 'A', 'A')
            """
        ),
        {"pc": postcode, "paon": paon, "saon": saon},
    )
    db_session.execute(text(backfill.ATTRIBUTES_INSERT))

    rows = db_session.execute(
        text("SELECT valuation_id, build_form, tenure, new_build FROM price_paid_attributes")
    ).all()
    assert len(rows) == 1
    valuation_id, build_form, tenure, new_build = rows[0]
    assert valuation_id == sale.id
    assert (build_form, tenure, new_build) == ("flat", "leasehold", True)


@pytest.mark.parametrize(
    ("code", "expected"),
    [("D", "detached"), ("S", "semi_detached"), ("T", "terraced"), ("F", "flat"), ("O", "other")],
)
def test_every_build_form_code_is_mapped(code, expected):
    backfill = _load("backfill_price_paid_attributes")
    assert re.search(rf"WHEN '{code}' THEN '{expected}'", backfill.ATTRIBUTES_INSERT) or (
        code == "O" and "ELSE 'other'" in backfill.ATTRIBUTES_INSERT
    )
