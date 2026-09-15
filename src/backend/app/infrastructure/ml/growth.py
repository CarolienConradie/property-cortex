"""
Price growth from repeat sales.

"How much has this area appreciated?" is usually answered by comparing median
prices across years, which conflates real appreciation with a change in what
happened to sell. If a district builds 300 new flats one year, its median falls
without a single property losing value.

A repeat-sales index avoids that by comparing each property **against itself**:
only addresses that sold at least twice contribute, and each contributes the
ratio between consecutive sales. It is the method behind Case-Shiller and the UK
HPI, and it is available here only because UK properties are keyed by address.

South Africa cannot support this at all. We hold one valuation roll year per
municipality, so no property has two observations and no growth figure can be
produced. The summary records that as an explicit reason rather than a number,
because inventing one would be worse than showing nothing.

The index is computed in SQL by `build_growth_summary` and read from two small
tables. It used to be computed per request in pandas, which was ~39 seconds at
2.4m UK sales. At the national 29.6m it pulled every sale into Python and did not
return: the UK recommender hung on its first request and held a database
connection until it was cancelled. Nothing in the answer changes between ingests,
so, like the coverage summary, it is rebuilt after each load instead.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# An address needs two sales far enough apart that the gap reflects the market
# rather than a resale, refurbishment flip, or correction of a mis-recorded price.
MIN_MONTHS_BETWEEN_SALES = 12

# Pairs implying an implausible annual move are excluded: they are typically a
# part-share transfer, a data error, or a property materially altered between
# sales. Repeat-sales indices conventionally trim these.
MAX_ANNUAL_GROWTH = 0.60
MIN_ANNUAL_GROWTH = -0.40

# A handful of pairs is not a growth rate. South Africa produced exactly ONE
# pair — a single property carrying two valuations, almost certainly the same
# parcel appearing in two municipal rolls — and that alone yielded an apparent
# "20.4% annual growth" for the whole country. Requiring a floor stops one
# accidental duplicate from being presented as a market trend.
MIN_PAIRS_FOR_INDEX = 500
MIN_PAIRS_PER_REGION = 100

GROWTH_TABLES = ("growth_by_country", "growth_by_region")

# Every consecutive pair of sales at one address, in a single window pass. The
# region is the later sale's, so a pair counts where the property is now. Growth is
# only computed for pairs far enough apart to use; the rest are kept so the summary
# can tell "no address ever sold twice" from "too few usable pairs". `id` breaks
# ties between same-day records, which the month floor then discards.
PAIRS = """
    INSERT INTO growth_pairs (country_code, region, months, annual_growth)
    SELECT
        :country,
        region,
        months,
        CASE WHEN months >= :min_months
             THEN power((price / prev_price)::float8, (12.0 / months)::float8) - 1 END
    FROM (
        SELECT
            {region_sql} AS region,
            v.market_value::numeric AS price,
            lag(v.market_value::numeric) OVER w AS prev_price,
            round((v.valuation_date - lag(v.valuation_date) OVER w) / 30.44, 1) AS months
        FROM property_valuations v
        JOIN properties p ON p.id = v.property_id
        WHERE p.country_code = :country
          AND v.source LIKE :source_pattern
          AND v.market_value > 0
        WINDOW w AS (PARTITION BY v.property_id ORDER BY v.valuation_date, v.id)
    ) consecutive
    WHERE prev_price IS NOT NULL
"""


@dataclass
class Growth:
    """Median annual growth per region, or the reason there is none."""

    by_region: dict[str, float]
    reason: str | None = None
    pairs: int = 0


class GrowthSummaryMissingError(RuntimeError):
    """The summary tables have not been built on this database."""


def build_growth_summary(db: Session) -> None:
    """
    Rebuild the growth tables from every recorded price. Does not commit.

    The pairs go to a temporary table first, so the published tables are only
    replaced — and locked — for the moment it takes to aggregate them, not for the
    minutes the window pass over every sale takes.
    """
    from app.infrastructure.ml.evaluation.harness import COUNTRY_REGION_SQL, COUNTRY_SOURCES

    # Left to itself the planner walks both tables in uuid order through their
    # primary-key indexes to skip a sort, which on 29.6m sales is one random heap
    # read per row: the first national build was still reading after 20 minutes.
    # A full pass wants sequential scans, a hash join and one big sort. SET LOCAL,
    # so this lasts only as long as the build's transaction.
    db.execute(text("SET LOCAL enable_indexscan = off"))
    db.execute(text("SET LOCAL enable_bitmapscan = off"))
    db.execute(text("SET LOCAL work_mem = '512MB'"))

    db.execute(text("DROP TABLE IF EXISTS growth_pairs"))
    db.execute(
        text(
            "CREATE TEMP TABLE growth_pairs "
            "(country_code text, region text, months numeric, annual_growth float8)"
        )
    )
    for country, source_pattern in COUNTRY_SOURCES.items():
        db.execute(
            text(PAIRS.format(region_sql=COUNTRY_REGION_SQL[country])),
            {
                "country": country,
                "source_pattern": source_pattern,
                "min_months": MIN_MONTHS_BETWEEN_SALES,
            },
        )
        logger.info("%s: repeat-sale pairs staged", country)

    usable = "g.annual_growth BETWEEN :low AND :high"
    trim = {"low": MIN_ANNUAL_GROWTH, "high": MAX_ANNUAL_GROWTH}
    db.execute(text("DROP TABLE IF EXISTS growth_by_country"))
    # Every country with prices gets a row, including one with no repeat sales, so
    # "not measurable" is recorded rather than inferred from an absence.
    db.execute(
        text(
            f"""
            CREATE TABLE growth_by_country AS
            SELECT
                c.country_code,
                count(g.country_code) AS repeat_sales,
                count(g.country_code) FILTER (WHERE {usable}) AS pairs,
                now() AS built_at
            FROM unnest(CAST(:countries AS text[])) AS c(country_code)
            LEFT JOIN growth_pairs g ON g.country_code = c.country_code
            GROUP BY c.country_code
            """
        ),
        trim | {"countries": list(COUNTRY_SOURCES)},
    )
    db.execute(text("DROP TABLE IF EXISTS growth_by_region"))
    # Regions with too few pairs are left out rather than shown with a noisy figure
    # that looks as authoritative as a well-supported one, and a country below the
    # index floor gets no regions at all.
    db.execute(
        text(
            f"""
            CREATE TABLE growth_by_region AS
            SELECT
                g.country_code,
                g.region,
                count(*) AS pairs,
                round(percentile_cont(0.5) WITHIN GROUP (ORDER BY g.annual_growth)::numeric, 4)
                    AS median_annual_growth,
                round((percentile_cont(0.5) WITHIN GROUP (ORDER BY g.months) / 12)::numeric, 1)
                    AS median_hold_years
            FROM growth_pairs g
            JOIN growth_by_country c ON c.country_code = g.country_code
            WHERE {usable}
              AND c.pairs >= :min_pairs
            GROUP BY g.country_code, g.region
            HAVING count(*) >= :min_region_pairs
            """
        ),
        trim | {"min_pairs": MIN_PAIRS_FOR_INDEX, "min_region_pairs": MIN_PAIRS_PER_REGION},
    )
    db.execute(text("CREATE INDEX ON growth_by_region (country_code)"))
    db.execute(text("DROP TABLE growth_pairs"))


def load_growth(db: Session, country: str) -> Growth:
    """
    Growth per region for `country`, read from the built summary.

    Raises GrowthSummaryMissingError when the tables have not been built, so callers
    can say which build step to run instead of scoring as if growth were
    unmeasurable — that would silently change what every recommendation means.
    """
    for table in GROWTH_TABLES:
        if db.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"}).scalar() is None:
            raise GrowthSummaryMissingError(table)

    summary = db.execute(
        text("SELECT repeat_sales, pairs FROM growth_by_country WHERE country_code = :c"),
        {"c": country},
    ).one_or_none()
    if summary is None or summary.repeat_sales == 0:
        return Growth(
            {},
            reason=(
                "no property has more than one recorded price. This country's source "
                "publishes a single valuation per property, so appreciation cannot be "
                "measured from it at any level of effort — it is a property of the data, "
                "not of the method."
            ),
        )
    if summary.pairs < MIN_PAIRS_FOR_INDEX:
        return Growth(
            {},
            pairs=summary.pairs,
            reason=(
                f"only {summary.pairs} usable sale pairs, below the {MIN_PAIRS_FOR_INDEX} "
                "needed for an index. This source publishes essentially one valuation per "
                "property, so appreciation cannot be measured from it — any figure derived "
                "from a handful of pairs would describe those pairs, not the market."
            ),
        )

    rows = db.execute(
        text("SELECT region, median_annual_growth FROM growth_by_region WHERE country_code = :c"),
        {"c": country},
    ).all()
    return Growth(
        {row.region: float(row.median_annual_growth) for row in rows}, pairs=summary.pairs
    )


__all__ = [
    "GROWTH_TABLES",
    "Growth",
    "GrowthSummaryMissingError",
    "build_growth_summary",
    "load_growth",
]
