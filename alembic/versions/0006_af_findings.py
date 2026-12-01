revision = "0006"
down_revision = "0005"

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


def upgrade():
    if "af_findings" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "af_findings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("rule_id", sa.String(length=16), nullable=False),
        sa.Column("evidence_id", sa.Integer(), nullable=True),
        sa.Column("event_ids", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("af_findings")
