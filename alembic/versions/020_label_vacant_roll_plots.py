"""Label vacant valuation-roll plots as vacant land.

The roll pipeline inferred property_type by testing use words before vacancy, so
a category that names both — "VACANT LAND - RESIDENTIAL", "Residential Vacant",
"Business & Commercial Vacant" — was claimed by its use word. 6,006 plots were
loaded as built: 5,706 empty stands as houses (3,031 Mossel Bay, 2,675
Theewaterskloof) and 300 vacant business and industrial plots as built ones.
Hessequa's RESVAC and Oudtshoorn's plain "VACANT LAND" came out right only
because they carry no use word to be claimed by.

That reached further than the model. Property search returned empty plots as
houses, the recommender could rank a bare stand as a house, and the evaluation's
per-type error report counted vacant land among houses.

The pipeline now decides vacancy from the rating category first (see
ValuationRollPipeline._infer_property_type). This applies the identical rule —
the word VACANT in the stored category — to the rows already loaded, so an
existing database and a fresh ingest agree. It is the rating category alone
because that is all the database stores; the pipeline reads only that column for
this decision too, for the same reason.

Revision ID: 020
Revises: 019
"""

from alembic import op

revision = "020"
down_revision = "019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        r"""
        UPDATE properties p
        SET property_type = 'vacant_land'
        FROM property_valuations v
        WHERE v.property_id = p.id
          AND starts_with(v.source, 'valuation_roll_')
          AND 'VACANT' = ANY (regexp_split_to_array(upper(v.category), '\s+'))
          AND p.property_type <> 'vacant_land'
        """
    )


def downgrade() -> None:
    # Deliberately a no-op. The previous labels were a bug, not a state worth
    # restoring, and the pipeline would produce these same labels on re-ingest.
    pass
