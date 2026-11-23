"""The "latest valuation per property" join, in one place.

A property has many valuations — a South African erf has one per roll year, an
English address has one per recorded sale, and some have twenty-four. Joining
`property_valuations` plainly therefore multiplies a property by its number of
price observations, which is not a bug you notice until a total exceeds the
number of things that exist: property search once reported 748,293 results over
490,762 properties.

Search was fixed with a LATERAL and the map was not, so the same join still
returned one map point per sale — twenty-four identical markers stacked on one
address, inflating every density read taken from them and spending the 5,000-row
cap on duplicates. Both call this now.
"""

from app.infrastructure.db.models.property import Property, PropertyValuation
from sqlalchemy import select


def latest_valuation_lateral():
    """Most recent valuation per property, as a LATERAL subquery."""
    return (
        select(
            PropertyValuation.market_value,
            PropertyValuation.source,
            PropertyValuation.category,
            PropertyValuation.valuation_date,
        )
        .where(PropertyValuation.property_id == Property.id)
        .order_by(PropertyValuation.valuation_date.desc())
        .limit(1)
        .lateral("latest_valuation")
    )


ROLL_SOURCE_PREFIX = "valuation_roll_"


def region_name(source: str | None, category: str | None) -> str | None:
    """
    The municipality or district a valuation belongs to.

    It lives in a different place per country. A South African roll row names its
    municipality in its source (`valuation_roll_mosselbay`); every UK sale shares
    one Price Paid source and keeps its district in `category`. Search and the map
    both need this. Search had it right; the map stripped the roll prefix only, so
    every UK point named its data source as its municipality:
    "land_registry_complete".
    """
    source = source or ""
    if source.startswith(ROLL_SOURCE_PREFIX):
        return source.removeprefix(ROLL_SOURCE_PREFIX) or None
    return (category or "").lower() or None
