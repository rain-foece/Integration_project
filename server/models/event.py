"""跨源时间线统一事件模型。"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from server.models.database import Base


class ForensicEvent(Base):
    """归一化后的取证事件，timestamp 一律为 aware UTC。"""

    __tablename__ = "forensic_events"
    __table_args__ = (
        Index("ix_events_case_ts", "case_id", "timestamp"),
        Index("ix_events_case_tool", "case_id", "source_tool"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_tool: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    entity_value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    source_timezone: Mapped[str] = mapped_column(String(16), nullable=False, default="UTC")
    tz_assumed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_ref: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class AFFinding(Base):
    """反取证检测命中记录。"""

    __tablename__ = "af_findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_id: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="warning")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
