"""Add weather_records and suburb_wind_scores

Revision ID: 011
Revises: 010
Create Date: 2026-08-02

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision: str = "011"
down_revision: str | None = "010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "weather_records",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.Column("temp_max_c", sa.Float()),
        sa.Column("temp_min_c", sa.Float()),
        sa.Column("temp_mean_c", sa.Float()),
        sa.Column("wind_speed_max_kmh", sa.Float()),
        sa.Column("wind_gust_max_kmh", sa.Float()),
        sa.Column("wind_direction_deg", sa.Float()),
        sa.Column("precipitation_mm", sa.Float()),
        sa.Column("weather_code", sa.Integer()),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime()),
        sa.UniqueConstraint("suburb_code", "recorded_at", "source", name="uq_weather_suburb_date"),
    )
    op.create_index("idx_weather_suburb", "weather_records", ["suburb_code"])
    op.create_index("idx_weather_recorded_at", "weather_records", ["recorded_at"])

    op.create_table(
        "suburb_wind_scores",
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code"), primary_key=True),
        sa.Column("mean_wind_speed_100m", sa.Float()),
        sa.Column("windiness_score", sa.Integer()),
        sa.Column("dominant_direction_deg", sa.Float()),
        sa.Column("peak_wind_month", sa.String(10)),
        sa.Column("windy_months", sa.String(100)),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime()),
        sa.Column("updated_at", sa.DateTime()),
    )


def downgrade() -> None:
    op.drop_table("suburb_wind_scores")
    op.drop_index("idx_weather_recorded_at", table_name="weather_records")
    op.drop_index("idx_weather_suburb", table_name="weather_records")
    op.drop_table("weather_records")
