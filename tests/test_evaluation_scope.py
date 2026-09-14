import uuid

import pytest
from app.infrastructure.ml.evaluation.harness import ADMINISTRATIVE_USE_CLASSES, SCOPES
from app.infrastructure.ml.evaluation.roll_categories import USE_CLASSES
from fastapi import HTTPException


def test_every_excluded_class_is_a_real_use_class():
    """A misspelt class would exclude nothing, and nothing would say so."""
    assert set(USE_CLASSES) >= ADMINISTRATIVE_USE_CLASSES


def test_scoping_never_touches_uk_rows():
    """Every UK row is `unspecified`; excluding that class would empty the GB model."""
    assert "unspecified" not in ADMINISTRATIVE_USE_CLASSES


def test_market_property_is_never_excluded():
    """Scope is by what a property IS: every traded class must stay in."""
    for traded in ("residential", "agricultural", "business", "industrial"):
        assert traded not in ADMINISTRATIVE_USE_CLASSES


def test_the_published_default_scope_is_market():
    assert SCOPES[0] == "market"


def _row(category):
    import pandas as pd

    return pd.Series(
        {
            "property_id": str(uuid.uuid4()),
            "category": category,
            "municipality": "mosselbay",
            "market_value": 25000.0,
        }
    )


@pytest.mark.parametrize(
    "category",
    ["MUNICIPAL PROPERTIES", "UNREGISTERED PROPERTIES", "PSINFR", "NATIONAL MONUMENTS"],
)
def test_the_valuation_endpoint_refuses_an_administrative_parcel(monkeypatch, category):
    from app.api.v1 import ml
    from app.infrastructure.ml.serving import valuation_model

    monkeypatch.setattr(valuation_model, "load_property_row", lambda db, pid: _row(category))
    monkeypatch.setattr(ml, "_valuation_model", lambda: pytest.fail("must not reach the model"))

    with pytest.raises(HTTPException) as refused:
        ml.explain_valuation(uuid.uuid4(), db=None)

    assert refused.value.status_code == 422
    assert "rather than a market price" in refused.value.detail
    assert "a unregistered" not in refused.value.detail


def test_the_valuation_endpoint_still_serves_market_property(monkeypatch):
    from app.api.v1 import ml
    from app.infrastructure.ml.serving import valuation_model

    class Model:
        def explain(self, row):
            return {"served": row["category"]}

    monkeypatch.setattr(valuation_model, "load_property_row", lambda db, pid: _row("RESIMP"))
    monkeypatch.setattr(ml, "_valuation_model", lambda: Model())

    assert ml.explain_valuation(uuid.uuid4(), db=None) == {"served": "RESIMP"}
