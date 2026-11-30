# 审计日志（AuditLog）数据模型

from datetime import datetime
from sqlalchemy import String, DateTime, func, JSON, UniqueConstraint, event, text
from sqlalchemy.orm import Mapped, mapped_column
from server.models.database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (UniqueConstraint("seq", name="uq_audit_logs_seq"),)

    seq: Mapped[int] = mapped_column(nullable=False, default=0, index=True, comment="全局链序号")
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="0" * 64, comment="前一条记录哈希")
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", comment="本条记录规范化哈希")
    integrity_status: Mapped[str] = mapped_column(String(16), nullable=False, default="valid", comment="完整性状态")
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[int | None] = mapped_column(
        nullable=True, index=True, comment="关联案件 ID"
    )
    action: Mapped[str] = mapped_column(String(256), nullable=False, comment="操作动作")
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="操作详情（JSON）")
    operator: Mapped[str | None] = mapped_column(String(128), nullable=True, comment="操作人")
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True, comment="操作人 IP 地址")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action='{self.action}', operator='{self.operator}')>"


@event.listens_for(AuditLog.__table__, "after_create")
def _install_append_only_triggers(target, connection, **kwargs):
    if connection.dialect.name != "sqlite":
        return
    for operation in ("UPDATE", "DELETE"):
        connection.execute(text(
            f"CREATE TRIGGER IF NOT EXISTS audit_logs_no_{operation.lower()} "
            f"BEFORE {operation} ON audit_logs BEGIN "
            "SELECT RAISE(ABORT, 'audit logs are append-only'); END"
        ))
