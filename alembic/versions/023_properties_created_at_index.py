"""Index the column property search sorts by.

`GET /properties/search` orders by `created_at DESC, id` — the default, and what
every unsorted request gets. No index covered it, so returning the first five
rows meant reading all 15.8m properties and sorting them on disk:

    Limit  (actual time=6916.374..6961.186 rows=5 loops=1)
      ->  Sort  (actual time=6878.808..6878.880 rows=1092 loops=5)
            Sort Key: p.created_at DESC NULLS LAST, p.id
            Sort Method: external merge  Disk: 100872kB
            Worker 0..3: external merge  Disk: 131856kB / 95704kB / 97936kB / 99272kB
            ->  Parallel Seq Scan on properties  (rows=3159548 loops=5)

The index matches the sort exactly, including NULLS LAST and the `id` tiebreak,
so the planner can walk it and stop after `page_size` rows.

Two indexes, not one. With only the unqualified sort index in place, a search
filtered to a country got *worse* — 81ms to 95s for `country=ZA`. The planner
switched to walking `created_at` in order and discarding non-matching rows, and
South African rows are 0.6% of the table and clustered by load order, so it read
most of the index before finding five of them. The composite index leads with
`country_code`, which lets the same walk start inside the matching rows.

Measured end to end through the API on the 15.8m-row database, page_size=5:

                        before      sort index only     both indexes
    no filter          297,289ms        2,872ms           1,488ms
    country=GB         155,189ms        2,137ms           1,355ms
    country=ZA              81ms       94,844ms              25ms

A price-bounded search still costs ~9s, because filtering on the joined value is
the one case where the count genuinely cannot drop the LATERAL. That is a real
remaining cost, not a fixed one.

Built without CONCURRENTLY: this is a single-writer analytics database that is
loaded in bulk and then read, so a brief write lock during the build costs
nothing, and CONCURRENTLY cannot run inside Alembic's transaction.

Revision ID: 023
Revises: 022
"""

from alembic import op

revision = "023"
down_revision = "022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_properties_created_at_id
            ON properties (created_at DESC NULLS LAST, id)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_properties_country_created_at_id
            ON properties (country_code, created_at DESC NULLS LAST, id)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_properties_country_created_at_id")
    op.execute("DROP INDEX IF EXISTS idx_properties_created_at_id")
