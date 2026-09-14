"""Per-sale Price Paid attributes: build form, tenure, new build.

Every Price Paid record says whether the dwelling is detached, semi-detached,
terraced or a flat, whether it was sold freehold or leasehold, and whether it was a
new build. The national loader read all three into its staging table and kept
none: detached, semi-detached and terraced were collapsed into one "house", with a
comment that the model "learns it from price level anyway" — but price is the
target, so the model can never see it at prediction time. Tenure and new-build
status were dropped entirely.

They are stored per sale, not per property, because they are facts about a
transaction: a house can be sold as a new build once and second-hand thereafter,
and a flat's lease can be extended into a share of freehold. A separate table
rather than three new columns on property_valuations, because the backfill then
inserts 29.6m narrow rows instead of rewriting a 29.6m-row table in place.

Revision ID: 022
Revises: 021
"""

from alembic import op

revision = "022"
down_revision = "021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS price_paid_attributes (
            valuation_id UUID PRIMARY KEY REFERENCES property_valuations(id) ON DELETE CASCADE,
            build_form   TEXT NOT NULL,
            tenure       TEXT NOT NULL,
            new_build    BOOLEAN NOT NULL,
            CONSTRAINT price_paid_build_form CHECK (
                build_form IN ('detached', 'semi_detached', 'terraced', 'flat', 'other')
            ),
            CONSTRAINT price_paid_tenure CHECK (tenure IN ('freehold', 'leasehold', 'unknown'))
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS price_paid_attributes")
