"""The data quality suites have to be able to pass on the data that exists.

The property suite bounded latitude to -34.99..-22.0 and longitude to
16.0..33.99 — South Africa. Those bounds were never updated when 15.7m UK
properties arrived, so the expectation could not pass on a single one of them.
Nothing in CI ran the suites, so nothing said so.
"""

import inspect

from app.infrastructure.quality import suites

# The extent of the loaded data, measured:
#   GB  latitude 49.8952 .. 55.7974   longitude -6.3527 .. 1.7587
ENGLAND_WALES_LAT = (49.8952, 55.7974)
ENGLAND_WALES_LON = (-6.3527, 1.7587)


def _bounds(source: str, column: str) -> tuple[float, float]:
    """Pull the min/max a suite asserts for one column, straight from its source."""
    import re

    match = re.search(
        rf'expect_column_values_to_be_between\(\s*"{column}",\s*'
        r"min_value=(-?[\d.]+),\s*max_value=(-?[\d.]+)",
        source,
    )
    assert match, f"no bounds expectation found for {column}"
    return float(match.group(1)), float(match.group(2))


def test_the_latitude_bound_contains_england_and_wales():
    low, high = _bounds(inspect.getsource(suites.suite_property_data), "latitude")
    assert low <= ENGLAND_WALES_LAT[0], f"min latitude {low} excludes the Isles of Scilly"
    assert high >= ENGLAND_WALES_LAT[1], f"max latitude {high} excludes the Scottish border"


def test_the_longitude_bound_contains_england_and_wales():
    low, high = _bounds(inspect.getsource(suites.suite_property_data), "longitude")
    assert low <= ENGLAND_WALES_LON[0], f"min longitude {low} excludes Pembrokeshire"
    assert high >= ENGLAND_WALES_LON[1], f"max longitude {high} excludes the Norfolk coast"


def test_the_bounds_are_not_so_wide_they_assert_nothing():
    """A bound of -180..180 would pass everything and catch nothing."""
    source = inspect.getsource(suites.suite_property_data)
    lat_low, lat_high = _bounds(source, "latitude")
    lon_low, lon_high = _bounds(source, "longitude")
    assert lat_high - lat_low < 20, "latitude bound is too wide to be a check"
    assert lon_high - lon_low < 20, "longitude bound is too wide to be a check"
