from decimal import Decimal
from app.infrastructure.pipelines.valuation_roll import ValuationRollPipeline


def test_infer_property_type():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    pipeline.municipality = "cape_town"

    assert pipeline._infer_property_type("RESIDENTIAL HOUSE") == "house"
    assert pipeline._infer_property_type("HOUSE") == "house"
    assert pipeline._infer_property_type("SECTIONAL TITLE") == "apartment"
    assert pipeline._infer_property_type("APARTMENT") == "apartment"
    assert pipeline._infer_property_type("FLAT") == "apartment"
    assert pipeline._infer_property_type("COMMERCIAL RETAIL") == "commercial"
    assert pipeline._infer_property_type("INDUSTRIAL WAREHOUSE") == "industrial"
    assert pipeline._infer_property_type("FACTORY") == "industrial"
    assert pipeline._infer_property_type("AGRICULTURAL HOLDING") == "farm"
    assert pipeline._infer_property_type("VACANT LAND") == "vacant_land"
    assert pipeline._infer_property_type("UNKNOWN CATEGORY") == "other"


def test_safe_decimal():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    assert pipeline._safe_decimal("500000") == Decimal("500000")
    assert pipeline._safe_decimal("1,500,000") == Decimal("1500000")
    assert pipeline._safe_decimal("R 2,000,000") is None
    assert pipeline._safe_decimal(750000) == Decimal("750000")
    assert pipeline._safe_decimal(0) == Decimal("0")
    assert pipeline._safe_decimal(None) is None
    assert pipeline._safe_decimal("") is None


def test_get_coord():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    geo = {"x": 18.4241, "y": -33.9249}
    assert pipeline._get_coord(geo, "x") == Decimal("18.4241")
    assert pipeline._get_coord(geo, "y") == Decimal("-33.9249")
    assert pipeline._get_coord({}, "x") is None
    assert pipeline._get_coord(None, "x") is None
    assert pipeline._get_coord({"x": None}, "x") is None


def test_extract_year():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    assert pipeline._extract_year("GV2025") == 2025
    assert pipeline._extract_year("Consolidated Roll 2024") == 2024
    assert pipeline._extract_year("Valuation Roll 2023-2024") == 2023
    assert pipeline._extract_year("No Year") is not None


def test_transform_cape_town_feature():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    pipeline.municipality = "cape_town"
    pipeline.config = {
        "name": "City of Cape Town",
        "province": "WC",
        "roll_name": "GV2025",
    }

    raw = [
        {
            "attributes": {
                "SG21_26_CODE": "123456789012345678901",
                "MARKET_VALUE": 2500000,
                "ERF_SIZE": 500,
                "CATEGORY": "RESIDENTIAL HOUSE",
                "OWNER_NAME": "John Doe",
                "PHYSICAL_ADDRESS": "123 Main St",
            },
            "geometry": {"x": 18.4241, "y": -33.9249},
        }
    ]

    df = pipeline.transform(raw)
    assert df.height == 1
    row = df.row(0, named=True)
    assert row["sg_code_21"] == "123456789012345678901"
    assert row["market_value"] == Decimal("2500000")
    assert row["erf_size_sq_m"] == Decimal("500")
    assert row["property_type"] == "house"
    assert row["municipality"] == "City of Cape Town"
    assert row["province_code"] == "WC"


def test_transform_missing_sg_code():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    pipeline.municipality = "cape_town"
    pipeline.config = {
        "name": "City of Cape Town",
        "province": "WC",
        "roll_name": "GV2025",
    }

    raw = [
        {
            "attributes": {
                "PROPERTY_REFERENCE": "REF001",
                "MARKET_VALUE": 1000000,
            },
            "geometry": {"x": 18.0, "y": -33.0},
        }
    ]

    df = pipeline.transform(raw)
    row = df.row(0, named=True)
    assert row["sg_code_21"] == "CT-REF001"


def test_transform_empty():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    pipeline.municipality = "cape_town"
    pipeline.config = {"name": "Test", "province": "WC", "roll_name": "Test"}
    df = pipeline.transform([])
    assert df.height == 0


def test_transform_handles_geojson_properties():
    pipeline = ValuationRollPipeline.__new__(ValuationRollPipeline)
    pipeline.municipality = "george"
    pipeline.config = {
        "name": "George Local Municipality",
        "province": "WC",
        "roll_name": "Consolidated",
    }

    raw = [
        {
            "properties": {
                "sg_code_21": "GEO12345",
                "market_value": 1800000,
                "category": "RESIDENTIAL",
            },
            "geometry": {"x": 22.0, "y": -34.0},
        }
    ]

    df = pipeline.transform(raw)
    row = df.row(0, named=True)
    assert row["sg_code_21"] == "GEO12345"
    assert row["market_value"] == Decimal("1800000")
