"""integrity chain

Revision ID: 0001
Revises:
"""

import json
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

from server.integrity.canonical import canonical_json, sha256_hex
from server.models.audit_log import AuditLog
from server.models.database import Base
import server.models

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _triggers(conn):
    if conn.dialect.name == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            conn.execute(sa.text(
                f"CREATE TRIGGER IF NOT EXISTS audit_logs_no_{operation.lower()} "
                f"BEFORE {operation} ON audit_logs BEGIN "
                "SELECT RAISE(ABORT, 'audit logs are append-only'); END"
            ))


def upgrade():
    conn = op.get_bind()
    Base.metadata.create_all(conn)
    columns = {c["name"] for c in sa.inspect(conn).get_columns("audit_logs")}
    additions = [
        sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prev_hash", sa.String(64), nullable=False, server_default="0" * 64),
        sa.Column("record_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("integrity_status", sa.String(16), nullable=False, server_default="valid"),
    ]
    missing = [column for column in additions if column.name not in columns]
    if missing:
        with op.batch_alter_table("audit_logs") as batch:
            for column in missing:
                batch.add_column(column)
    rows = conn.execute(sa.text("SELECT * FROM audit_logs ORDER BY id")).mappings().all()
    previous = "0" * 64
    for seq, row in enumerate(rows, 1):
        created = row["created_at"]
        if isinstance(created, str):
            created = datetime.fromisoformat(created)
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        detail = row["detail"]
        if isinstance(detail, str):
            detail = json.loads(detail)
        record = AuditLog(
            seq=seq, case_id=row["case_id"], action=row["action"], detail=detail,
            operator=row["operator"], ip_address=row["ip_address"], created_at=created,
            prev_hash=previous, integrity_status="valid",
        )
        digest = sha256_hex(canonical_json({
            "seq": seq, "case_id": record.case_id, "action": record.action,
            "detail": record.detail, "operator": record.operator,
            "ip_address": record.ip_address, "created_at": created.astimezone(timezone.utc).isoformat(),
            "prev_hash": previous,
        }))
        conn.execute(sa.text(
            "UPDATE audit_logs SET seq=:seq, prev_hash=:prev, record_hash=:digest WHERE id=:id"
        ), {"seq": seq, "prev": previous, "digest": digest, "id": row["id"]})
        previous = digest
    indexes = {index["name"] for index in sa.inspect(conn).get_indexes("audit_logs")}
    if "ix_audit_logs_seq" not in indexes:
        op.create_index("ix_audit_logs_seq", "audit_logs", ["seq"], unique=True)
    _triggers(conn)


def downgrade():
    conn = op.get_bind()
    if conn.dialect.name == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            conn.execute(sa.text(f"DROP TRIGGER IF EXISTS audit_logs_no_{operation.lower()}"))
    with op.batch_alter_table("audit_logs") as batch:
        batch.drop_index("ix_audit_logs_seq")
        batch.drop_column("integrity_status")
        batch.drop_column("record_hash")
        batch.drop_column("prev_hash")
        batch.drop_column("seq")
