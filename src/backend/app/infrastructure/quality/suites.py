from great_expectations.validator.validator import Validator


def suite_property_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("sg_code_21")
    validator.expect_column_values_to_be_unique("sg_code_21")
    validator.expect_column_values_to_not_be_null("property_type")
    validator.expect_column_values_to_not_be_null("latitude")
    validator.expect_column_values_to_not_be_null("longitude")
    validator.expect_column_values_to_be_between("latitude", min_value=-34.99, max_value=-22.0)
    validator.expect_column_values_to_be_between("longitude", min_value=16.0, max_value=33.99)
    validator.expect_column_values_to_be_in_set(
        "property_type",
        [
            "house",
            "apartment",
            "townhouse",
            "duplex",
            "land",
            "commercial",
            "industrial",
            "farm",
            "flat",
            "cluster",
            "semi-detached",
            "cottage",
        ],
    )
    validator.expect_column_values_to_be_between("erf_size_sq_m", min_value=0, max_value=1_000_000)
    validator.expect_column_values_to_be_between("bedrooms", min_value=0, max_value=50)
    validator.expect_column_values_to_be_between("bathrooms", min_value=0, max_value=50)
    validator.expect_column_values_to_be_between("parking", min_value=0, max_value=50)
    validator.expect_column_values_to_be_between("year_built", min_value=1650, max_value=2026)
    validator.expect_column_values_to_not_be_null("created_at")
    validator.expect_column_to_exist("id")
    validator.expect_column_to_exist("h3_8")
    validator.expect_column_to_exist("h3_9")
    validator.expect_column_to_exist("h3_10")
    validator.expect_column_values_to_not_be_null("location")
    return validator


def suite_suburb_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("code")
    validator.expect_column_values_to_be_unique("code")
    validator.expect_column_values_to_not_be_null("name")
    validator.expect_column_values_to_not_be_null("municipality_code")
    validator.expect_column_values_to_not_be_null("province_code")
    validator.expect_column_values_to_be_between("population", min_value=0, max_value=5_000_000)
    validator.expect_column_values_to_be_between("avg_income", min_value=0, max_value=10_000_000)
    validator.expect_column_values_to_be_between("crime_index", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("walk_score", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("transit_score", min_value=0, max_value=100)
    validator.expect_column_to_exist("geometry")
    validator.expect_column_to_exist("created_at")
    return validator


def suite_crime_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("police_station")
    validator.expect_column_values_to_not_be_null("crime_category")
    validator.expect_column_values_to_not_be_null("incident_count")
    validator.expect_column_values_to_not_be_null("year")
    validator.expect_column_values_to_be_between("incident_count", min_value=0, max_value=1_000_000)
    validator.expect_column_values_to_be_between("year", min_value=2000, max_value=2026)
    validator.expect_column_values_to_be_between("quarter", min_value=1, max_value=4)
    validator.expect_column_values_to_be_in_set(
        "crime_category",
        [
            "contact crime",
            "sexual offences",
            "property crime",
            "robbery",
            "burglary",
            "theft",
            "drug crime",
            "damage to property",
            "commercial crime",
            "arson",
            "murder",
            "assault",
            "hijacking",
        ],
    )
    return validator


def suite_economics_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("indicator_code")
    validator.expect_column_values_to_not_be_null("indicator_name")
    validator.expect_column_values_to_not_be_null("value")
    validator.expect_column_values_to_not_be_null("date")
    validator.expect_column_values_to_not_be_null("frequency")
    validator.expect_column_values_to_be_between("value", min_value=-100, max_value=1_000_000)
    validator.expect_column_values_to_be_in_set(
        "frequency", ["daily", "weekly", "monthly", "quarterly", "annually"]
    )
    return validator


def suite_feature_store_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("sg_code_21")
    validator.expect_column_values_to_be_unique("sg_code_21")
    validator.expect_column_values_to_not_be_null("latitude")
    validator.expect_column_values_to_not_be_null("longitude")
    validator.expect_column_values_to_be_between("latitude", min_value=-34.99, max_value=-22.0)
    validator.expect_column_values_to_be_between("longitude", min_value=16.0, max_value=33.99)
    validator.expect_column_values_to_be_between("erf_size_sq_m", min_value=0, max_value=1_000_000)

    cols = validator.columns()
    distance_cols = [
        c
        for c in cols
        if ("distance" in c.lower() or "count" in c.lower()) and c not in ("crime_index",)
    ]
    for col in distance_cols:
        if col in cols:
            validator.expect_column_values_to_be_between(col, min_value=0, max_value=500_000)

    validator.expect_column_values_to_be_between("crime_index", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("avg_income", min_value=0, max_value=10_000_000)
    validator.expect_column_to_exist("predicted_value")
    validator.expect_column_to_exist("prediction_lower_bound")
    validator.expect_column_to_exist("prediction_upper_bound")
    return validator


def suite_census_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("ward_code")
    validator.expect_column_values_to_not_be_null("census_year")
    validator.expect_column_values_to_be_between("census_year", min_value=1996, max_value=2026)
    validator.expect_column_values_to_be_between(
        "total_population", min_value=0, max_value=10_000_000
    )
    validator.expect_column_values_to_be_between(
        "household_count", min_value=0, max_value=3_000_000
    )
    validator.expect_column_values_to_be_between(
        "population_density", min_value=0, max_value=100_000
    )
    validator.expect_column_values_to_be_between("median_age", min_value=0, max_value=120)
    validator.expect_column_values_to_be_between("female_pct", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("male_pct", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("employed_pct", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("unemployed_pct", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("higher_edu_pct", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between("formal_dwelling_pct", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between(
        "informal_dwelling_pct", min_value=0, max_value=100
    )
    validator.expect_column_values_to_be_between("electricity_pct", min_value=0, max_value=100)
    validator.expect_column_values_to_be_between(
        "avg_household_income", min_value=0, max_value=10_000_000
    )
    return validator


def suite_valuation_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("property_id")
    validator.expect_column_values_to_not_be_null("valuation_date")
    validator.expect_column_values_to_not_be_null("market_value")
    validator.expect_column_values_to_not_be_null("source")
    validator.expect_column_values_to_be_between(
        "market_value", min_value=1_000, max_value=500_000_000
    )
    validator.expect_column_values_to_be_between("roll_year", min_value=2000, max_value=2026)
    validator.expect_column_values_to_not_be_null("category")
    return validator


def suite_sales_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("property_id")
    validator.expect_column_values_to_not_be_null("sale_date")
    validator.expect_column_values_to_not_be_null("sale_price")
    validator.expect_column_values_to_not_be_null("source")
    validator.expect_column_values_to_be_between(
        "sale_price", min_value=1_000, max_value=500_000_000
    )
    validator.expect_column_values_to_be_between(
        "sale_date", min_value="1900-01-01", max_value="2026-12-31"
    )
    return validator


def suite_osm_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("osm_id")
    validator.expect_column_values_to_be_unique("osm_id")
    validator.expect_column_values_to_not_be_null("amenity_type")
    validator.expect_column_values_to_not_be_null("latitude")
    validator.expect_column_values_to_not_be_null("longitude")
    validator.expect_column_values_to_be_between("latitude", min_value=-34.99, max_value=-22.0)
    validator.expect_column_values_to_be_between("longitude", min_value=16.0, max_value=33.99)
    return validator


SUITE_REGISTRY = {
    "property": suite_property_data,
    "suburb": suite_suburb_data,
    "crime": suite_crime_data,
    "economics": suite_economics_data,
    "feature_store": suite_feature_store_data,
    "census": suite_census_data,
    "valuation": suite_valuation_data,
    "sales": suite_sales_data,
    "osm": suite_osm_data,
}


def get_suite_names() -> list[str]:
    return list(SUITE_REGISTRY.keys())
