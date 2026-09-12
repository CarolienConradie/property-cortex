from decimal import Decimal

import polars as pl
import pytest
from app.infrastructure.pipelines.valuation_roll import (
    DENIED_FIELD_TOKENS,
    MUNICIPALITIES,
    ValuationRollPipeline,
    _assert_fields_permitted,
)


def make_pipeline(municipality="oudtshoorn"):
    return ValuationRollPipeline(db=None, municipality=municipality)


def test_infer_property_type():
    p = make_pipeline()
    assert p._infer_property_type("RESIDENTIAL") == "house"
    assert p._infer_property_type("SECTIONAL TITLE") == "apartment"
    assert p._infer_property_type("BUSINESS & COMMERCIAL") == "commercial"
    assert p._infer_property_type("INDUSTRIAL") == "industrial"
    assert p._infer_property_type("AGRICULTURAL") == "farm"
    assert p._infer_property_type("VACANT LAND") == "vacant_land"
    assert p._infer_property_type("") == "other"


@pytest.mark.parametrize(
    "category",
    [
        # Each names a use AND says the plot is empty. The use words used to
        # win, so 6,006 plots were loaded as built — 5,706 of them as houses.
        "VACANT LAND - RESIDENTIAL",
        "Residential Vacant",
        "VACANT LAND - BUSINESS",
        "Business & Commercial Vacant",
        "Industrial Vacant",
    ],
)
def test_a_vacant_plot_is_vacant_land_whatever_use_it_names(category):
    assert make_pipeline()._infer_property_type(category) == "vacant_land"


def test_a_vacant_rating_category_is_not_overruled_by_the_land_use_name():
    """A "PUBLIC" in the land-use name must not read as a PUB code first."""
    p = make_pipeline()
    assert p._infer_property_type("VACANT LAND - RESIDENTIAL", "Public Open Space") == (
        "vacant_land"
    )


def test_vacancy_in_the_land_use_name_alone_does_not_overrule_a_built_category():
    """Only the rating category is decisive; that is what migration 020 can see."""
    p = make_pipeline()
    assert p._infer_property_type("RESIDENTIAL PROPERTIES", "Vacant") == "house"
    assert p._infer_property_type("", "Vacant Erf") == "vacant_land"


def test_a_built_plot_is_still_read_by_its_use():
    p = make_pipeline()
    assert p._infer_property_type("RESIDENTIAL PROPERTIES") == "house"
    assert p._infer_property_type("Residential") == "house"
    assert p._infer_property_type("RESIMP") == "house"
    assert p._infer_property_type("RESVAC") == "vacant_land"


def test_infer_property_type_handles_afrikaans_use_categories():
    """Theewaterskloof's use_category column is in Afrikaans."""
    p = make_pipeline("theewaterskloof")
    assert p._infer_property_type("Agriculture LANDBOU") == "farm"
    assert p._infer_property_type("Residential WOONHUIS") == "house"


def test_safe_decimal():
    p = make_pipeline()
    assert p._safe_decimal("1 500 000") == Decimal("1500000")
    assert p._safe_decimal("1,250.50") == Decimal("1250.50")
    assert p._safe_decimal(None) is None
    assert p._safe_decimal("not a number") is None


def test_unknown_municipality_rejected():
    with pytest.raises(KeyError, match="Unknown municipality"):
        ValuationRollPipeline(db=None, municipality="atlantis")


# --------------------------------------------------------------- privacy guard


def test_denylist_rejects_personal_fields():
    for field in ("OWNER_NAME", "Full_Names_of_Owner_s_", "balance_90_days", "indigent"):
        with pytest.raises(ValueError, match="Refusing to request field"):
            _assert_fields_permitted([field])


def test_every_configured_allowlist_is_permitted():
    """
    Guards against a future edit quietly adding owner or account data to a
    municipality's field map.
    """
    for name, config in MUNICIPALITIES.items():
        requested = sorted(set(config["fields"].values()))
        _assert_fields_permitted(requested), name
        if config.get("geometry_layer"):
            _assert_fields_permitted([config["geometry_key"]])


def test_denylist_is_case_insensitive():
    with pytest.raises(ValueError):
        _assert_fields_permitted(["OwNeR_Of_ReCoRd"])


def test_denied_tokens_cover_the_known_sensitive_columns():
    assert {"owner", "indigent", "balance", "consumption"} <= set(DENIED_FIELD_TOKENS)


# ------------------------------------------------- sectional-title unit coding


def test_unit_code_rebuilds_distinct_sg_codes():
    p = make_pipeline("theewaterskloof")
    base = "C01300030000209700000"
    assert p._unit_code(base, 1) == "C01300030000209700001"
    assert p._unit_code(base, 24) == "C01300030000209700024"
    assert p._unit_code(base, 1) != p._unit_code(base, 2)
    assert len(p._unit_code(base, 24)) == 21
    assert p._unit_code(base, 24).startswith(base[:16])


def test_unit_code_ignores_rows_that_are_not_units():
    p = make_pipeline("theewaterskloof")
    base = "C01300030000209700000"
    assert p._unit_code(base, None) is None
    assert p._unit_code(base, 0) is None
    assert p._unit_code(base, "not a number") is None
    # A code that already carries a unit suffix must not be rewritten.
    assert p._unit_code("C01300000000007200098", 5) is None


def test_parent_parcel_zeroes_the_unit_segment():
    p = make_pipeline("theewaterskloof")
    assert p._parent_parcel("C01300000000007200098") == "C01300000000007200000"
    assert p._parent_parcel("SHORT") is None


# ----------------------------------------------------------------- deduplication


def _dedup_frame(rows):
    return pl.DataFrame(
        rows,
        orient="row",
        schema={
            "sg_code_21": pl.Utf8,
            "scheme_base": pl.Utf8,
            "is_unit": pl.Boolean,
            "latitude": pl.Float64,
            "longitude": pl.Float64,
            "market_value": pl.Int64,
        },
    )


def test_dedup_drops_scheme_parent_when_units_exist():
    """
    A sectional-title scheme is published both as the whole building and as its
    individual units. Keeping both would count the same structure twice.
    """
    p = make_pipeline("theewaterskloof")
    base = "C01300030000209700000"
    df = _dedup_frame(
        [
            (base, base, False, -34.2, 19.1, 6813500),  # the scheme itself
            (base[:16] + "00001", base, True, -34.2, 19.1, 491500),
            (base[:16] + "00002", base, True, -34.2, 19.1, 491500),
        ]
    )
    out = p._deduplicate(df)
    assert out.height == 2
    assert base not in out["sg_code_21"].to_list()
    assert p.stats["scheme_parents_dropped"] == 1


def test_dedup_keeps_standalone_property_with_no_units():
    p = make_pipeline("theewaterskloof")
    code = "C01300030000111100000"
    df = _dedup_frame([(code, code, False, -34.2, 19.1, 900000)])
    out = p._deduplicate(df)
    assert out.height == 1
    assert out["sg_code_21"].to_list() == [code]


def test_dedup_merges_multipolygon_parcels_to_their_mean_position():
    """
    Oudtshoorn returns one identical row per polygon for a multi-part parcel.
    These are one property, not several.
    """
    p = make_pipeline()
    code = "C05400010000220200000"
    df = _dedup_frame(
        [
            (code, code, False, -33.68, 22.20, 500000),
            (code, code, False, -33.70, 22.22, 500000),
        ]
    )
    out = p._deduplicate(df)
    assert out.height == 1
    assert out["latitude"][0] == pytest.approx(-33.69)
    assert out["longitude"][0] == pytest.approx(22.21)
    assert out["market_value"][0] == 500000
    assert p.stats["multipolygon_rows_merged"] == 1


def test_dedup_output_has_unique_keys():
    """The properties table has a UNIQUE constraint on sg_code_21."""
    p = make_pipeline()
    code = "C05400010000220200000"
    df = _dedup_frame([(code, code, False, -33.68, 22.20, 500000)] * 5)
    out = p._deduplicate(df)
    assert out.height == out["sg_code_21"].n_unique() == 1


# --------------------------------------------------------------------- transform


def _oudtshoorn_feature(**overrides):
    attrs = {
        "SG_CODE": "C02700000000008400000",
        "Market_Value": 1800000,
        "Extent__M2_": 650.0,
        "Category_of_Property": "RESIDENTIAL",
        "Physical_Address_of_the_Property": "12 Main Rd",
        "Township_Name": "OUDTSHOORN",
        "ERF_No": 84,
        "DATE_STAMP": 1319673600000,
    }
    attrs.update(overrides)
    return {"attributes": attrs, "centroid": {"x": 22.2014, "y": -33.8081}}


def test_transform_builds_a_loadable_row():
    p = make_pipeline()
    df = p.transform({"rows": [_oudtshoorn_feature()], "centroids": {}})
    assert df.height == 1
    row = df.row(0, named=True)
    assert row["sg_code_21"] == "C02700000000008400000"
    assert row["market_value"] == Decimal("1800000")
    assert row["property_type"] == "house"
    assert row["location_accuracy"] == "parcel_centroid"
    assert float(row["latitude"]) == pytest.approx(-33.8081)
    assert row["valuation_date"].year == 2011  # from DATE_STAMP epoch ms


def test_transform_skips_rows_without_value_or_sg_code():
    p = make_pipeline()
    df = p.transform(
        {
            "rows": [
                _oudtshoorn_feature(SG_CODE=None),
                _oudtshoorn_feature(Market_Value=0),
                _oudtshoorn_feature(Market_Value=None),
            ],
            "centroids": {},
        }
    )
    assert df.height == 0
    assert p.stats["no_sg_code"] == 1
    assert p.stats["no_value"] == 2


def test_transform_nulls_implausible_erf_sizes():
    """Oudtshoorn's extent column mixes units; absurd values must not reach the model."""
    p = make_pipeline()
    df = p.transform({"rows": [_oudtshoorn_feature(Extent__M2_=-5)], "centroids": {}})
    assert df["erf_size_sq_m"][0] is None
    assert p.stats["bad_erf_size"] == 1


def _twk_row(sg_code, **overrides):
    attrs = {
        "sgnumberonly21digits": sg_code,
        "market_value": 491500,
        "deeds_extent": 46,
        "rates_category": "Residential",
        "use_category": "WOONHUIS",
        "surburb": "GREYTON",
        "erf_number": 2097,
        "effective_date": 1530403200000,
        "scheme_unit_no": None,
    }
    attrs.update(overrides)
    return {"attributes": attrs}


def test_transform_geocodes_directly_when_the_code_is_in_the_cadastre():
    p = make_pipeline("theewaterskloof")
    base = "C01300030000209700000"
    df = p.transform({"rows": [_twk_row(base)], "centroids": {base: (19.1, -34.2)}})
    assert df["location_accuracy"][0] == "parcel_centroid"
    assert p.stats["geocoded_parent"] == 0


def test_transform_falls_back_to_parent_parcel_geometry():
    """
    Portions and units carry a non-zero suffix that the cadastre layer does not
    hold individually, so they inherit the parent parcel's position.
    """
    p = make_pipeline("theewaterskloof")
    portion = "C01300000000007200098"
    parent = "C01300000000007200000"
    df = p.transform({"rows": [_twk_row(portion)], "centroids": {parent: (19.1, -34.2)}})
    assert df.height == 1
    assert df["location_accuracy"][0] == "parent_parcel"
    assert float(df["longitude"][0]) == pytest.approx(19.1)
    assert p.stats["geocoded_parent"] == 1


def test_transform_drops_rows_that_cannot_be_geocoded():
    p = make_pipeline("theewaterskloof")
    rows = [
        {
            "attributes": {
                "sgnumberonly21digits": "C01399990000999900000",
                "market_value": 100000,
                "deeds_extent": 100,
                "rates_category": "Residential",
                "use_category": "WOONHUIS",
                "surburb": "NOWHERE",
                "erf_number": 9999,
                "effective_date": 1530403200000,
                "scheme_unit_no": None,
            }
        }
    ]
    df = p.transform({"rows": rows, "centroids": {}})
    assert df.height == 0
    assert p.stats["no_geometry"] == 1


def test_transform_empty():
    p = make_pipeline()
    assert p.transform({"rows": [], "centroids": {}}).height == 0


def test_source_tag_matches_training_provenance_gate():
    """ensemble.py only trains on sources starting with this prefix."""
    from app.infrastructure.ml.training.ensemble import REAL_VALUATION_SOURCE_PREFIX

    for municipality in MUNICIPALITIES:
        tag = ValuationRollPipeline(db=None, municipality=municipality).source_tag
        assert tag.startswith(REAL_VALUATION_SOURCE_PREFIX)
        assert len(tag) <= 50  # PropertyValuation.source is String(50)
