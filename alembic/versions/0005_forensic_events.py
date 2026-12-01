revision = "0005"
down_revision = "0004"

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


def upgrade():
    if "forensic_events" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "forensic_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("evidence_id", sa.Integer(), nullable=False),
        sa.Column("source_tool", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_value", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("source_timezone", sa.String(length=16), nullable=False),
        sa.Column("tz_assumed", sa.Boolean(), nullable=False),
        sa.Column("raw_ref", sa.Text(), nullable=False),
    )
    op.create_index("ix_events_case_ts", "forensic_events", ["case_id", "timestamp"])
    op.create_index("ix_events_case_tool", "forensic_events", ["case_id", "source_tool"])


def downgrade():
    op.drop_index("ix_events_case_tool", table_name="forensic_events")
    op.drop_index("ix_events_case_ts", table_name="forensic_events")
    op.drop_table("forensic_events")
