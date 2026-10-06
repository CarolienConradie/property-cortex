"""Drop one of two identical unique indexes on properties.sg_code_21.

    properties_sg_code_21_key  UNIQUE btree (sg_code_21)   <- the column's own constraint
    idx_properties_sg_code     UNIQUE btree (sg_code_21)   <- added again by hand

Two identical unique indexes on a 15.8m-row table: the storage is paid twice and
every insert and update maintains both for no benefit. The one backing the
UNIQUE constraint stays, because dropping that would drop the constraint with
it.

Revision ID: 025
Revises: 024
"""

from alembic import op

revision = "025"
down_revision = "024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_properties_sg_code")


def downgrade() -> None:
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_properties_sg_code
            ON properties (sg_code_21)
        """
    )
