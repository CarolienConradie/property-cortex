from great_expectations.validator.validator import Validator


def suite_property_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("sg_code_21")
    validator.expect_column_values_to_be_unique("sg_code_21")
    validator.expect_column_values_to_not_be_null("property_type")
    validator.expect_column_values_to_not_be_null("latitude")
    validator.expect_column_values_to_not_be_null("longitude")
    # England and Wales. These were South African bounds (-34.99..-22.0 and
    # 16.0..33.99) and were never updated when the UK data arrived, so this
    # expectation would have failed on all 15.7m UK properties — a suite that
    # cannot pass is the same as no suite. It went unnoticed because nothing in
    # CI ran it.
    #
    # Observed extent of the loaded data, with a small margin:
    #   latitude   49.8952 .. 55.7974   (Isles of Scilly to the Scottish border)
    #   longitude  -6.3527 ..  1.7587   (Pembrokeshire to the Norfolk coast)
    validator.expect_column_values_to_be_between("latitude", min_value=49.5, max_value=56.0)
    validator.expect_column_values_to_be_between("longitude", min_value=-6.5, max_value=2.0)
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


def suite_osm_data(validator: Validator) -> Validator:
    validator.expect_column_values_to_not_be_null("osm_id")
    validator.expect_column_values_to_be_unique("osm_id")
    validator.expect_column_values_to_not_be_null("amenity_type")
    validator.expect_column_values_to_not_be_null("latitude")
    validator.expect_column_values_to_not_be_null("longitude")
    # England and Wales. These were South African bounds (-34.99..-22.0 and
    # 16.0..33.99) and were never updated when the UK data arrived, so this
    # expectation would have failed on all 15.7m UK properties — a suite that
    # cannot pass is the same as no suite. It went unnoticed because nothing in
    # CI ran it.
    #
    # Observed extent of the loaded data, with a small margin:
    #   latitude   49.8952 .. 55.7974   (Isles of Scilly to the Scottish border)
    #   longitude  -6.3527 ..  1.7587   (Pembrokeshire to the Norfolk coast)
    validator.expect_column_values_to_be_between("latitude", min_value=49.5, max_value=56.0)
    validator.expect_column_values_to_be_between("longitude", min_value=-6.5, max_value=2.0)
    return validator


# Six suites — suburb, crime, economics, feature_store, census and sales —
# validated tables migration 018 dropped. DataQualityPipeline defaults to every
# registered suite, and its extract swallows the resulting error and hands the
# validator an empty frame, so each one logged a warning and checked nothing.
# A quality suite that always passes because it has no rows is worse than an
# absent one: it makes the report say six more things were verified.
SUITE_REGISTRY = {
    "property": suite_property_data,
    "valuation": suite_valuation_data,
    "osm": suite_osm_data,
}


def get_suite_names() -> list[str]:
    return list(SUITE_REGISTRY.keys())
