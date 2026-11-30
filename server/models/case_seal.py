from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from server.models.database import Base


class CaseSeal(Base):
    __tablename__ = "case_seals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    merkle_root: Mapped[str] = mapped_column(String(64), nullable=False)
    chain_tip: Mapped[str] = mapped_column(String(64), nullable=False)
    signature: Mapped[str] = mapped_column(String(128), nullable=False)
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp_status: Mapped[str] = mapped_column(String(16), nullable=False, default="local")
    timestamp_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp_ca: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp_serial: Mapped[str | None] = mapped_column(String(256), nullable=True)
    timestamp_time: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sealed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sealed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
