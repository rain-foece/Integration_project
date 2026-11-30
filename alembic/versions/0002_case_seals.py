"""case seals

Revision ID: 0002
Revises: 0001
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    if "case_seals" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "case_seals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("case_id", sa.Integer(), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("merkle_root", sa.String(64), nullable=False),
        sa.Column("chain_tip", sa.String(64), nullable=False),
        sa.Column("signature", sa.String(128), nullable=False),
        sa.Column("public_key", sa.Text(), nullable=False),
        sa.Column("timestamp_status", sa.String(16), nullable=False, server_default="local"),
        sa.Column("timestamp_token", sa.Text(), nullable=True),
        sa.Column("timestamp_serial", sa.String(256), nullable=True),
        sa.Column("timestamp_time", sa.String(64), nullable=True),
        sa.Column("sealed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sealed_by", sa.String(128), nullable=True),
        sa.UniqueConstraint("case_id", name="uq_case_seals_case_id"),
    )
    op.create_index("ix_case_seals_case_id", "case_seals", ["case_id"], unique=True)


def downgrade():
    op.drop_index("ix_case_seals_case_id", table_name="case_seals")
    op.drop_table("case_seals")
