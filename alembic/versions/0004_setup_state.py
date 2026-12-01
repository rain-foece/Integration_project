"""persist desktop setup completion

Revision ID: 0004
Revises: 0003
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    if "setup_state" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "setup_state",
        sa.Column("id", sa.Integer(), primary_key=True),
    )


def downgrade():
    op.drop_table("setup_state")
