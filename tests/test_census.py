from app.infrastructure.pipelines.census2022 import (
    _build_column_map,
    _parse_ward_code,
    _safe_float,
    _safe_int,
    EXPECTED_COLUMNS,
)


def test_expected_columns_defined():
    assert "ward_code" in EXPECTED_COLUMNS
    assert "total_population" in EXPECTED_COLUMNS
    assert "household_count" in EXPECTED_COLUMNS


def test_build_column_map():
    header = ["Ward Code", "Total Population", "Households", "Employed %"]
    mapping = _build_column_map(header)
    assert "ward_code" in mapping
    assert "total_population" in mapping
    assert "household_count" in mapping


def test_build_column_map_case_insensitive():
    header = ["ward_code", "population", "households_total"]
    mapping = _build_column_map(header)
    assert "ward_code" in mapping


def test_build_column_map_no_match():
    header = ["col_a", "col_b", "col_c"]
    mapping = _build_column_map(header)
    assert mapping == {}


def test_parse_ward_code_valid():
    assert _parse_ward_code("19100001") == "19100001"
    assert _parse_ward_code(19100001) == "19100001"


def test_parse_ward_code_cleaned():
    assert _parse_ward_code("'19100001'") == "19100001"
    assert _parse_ward_code('"19100001"') == "19100001"


def test_parse_ward_code_invalid():
    assert _parse_ward_code("") == ""
    assert _parse_ward_code(None) == ""
    assert _parse_ward_code("None") == ""
    assert _parse_ward_code("nan") == ""
    assert _parse_ward_code("null") == ""


def test_parse_ward_code_digit_extraction():
    val = _parse_ward_code("WC19100001")
    assert val == "19100001"


def test_safe_float():
    assert _safe_float("500000") == 500000.0
    assert _safe_float("1,500,000") == 1500000.0
    assert _safe_float("45.5%") == 45.5
    assert _safe_float(None) is None
    assert _safe_float("") is None
    assert _safe_float("N/A") is None


def test_safe_int():
    assert _safe_int("500000") == 500000
    assert _safe_int("2500") == 2500
    assert _safe_int(None) is None
    assert _safe_int("") is None


def test_saps_crime_column_mapping():
    from app.infrastructure.pipelines.saps_crime import _detect_column_mapping

    standard_header = ["station", "crime_category", "incidents", "year", "quarter"]
    mapping = _detect_column_mapping(standard_header)
    assert mapping["station"] == "station"
    assert mapping["crime_category"] == "crime_category"
    assert mapping["count"] == "incidents"
    assert mapping["year"] == "year"

    alt_header = ["police_station", "category", "count", "financial_year"]
    mapping = _detect_column_mapping(alt_header)
    assert "police_station" in mapping.values()
    assert "financial_year" in mapping.values()
