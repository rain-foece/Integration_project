"""persist timestamp trust root

Revision ID: 0003
Revises: 0002
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("case_seals")}
    if "timestamp_ca" in columns:
        return
    with op.batch_alter_table("case_seals") as batch:
        batch.add_column(sa.Column("timestamp_ca", sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table("case_seals") as batch:
        batch.drop_column("timestamp_ca")
