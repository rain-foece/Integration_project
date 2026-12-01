"""时间线存储层：事件归一化、批量写入与范围查询。"""

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import attributes

from server.models.event import ForensicEvent


def _offset_label(dt: datetime) -> str:
    offset = dt.utcoffset()
    if offset is None:
        return "UTC"
    total = int(offset.total_seconds())
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    return f"{sign}{total // 3600:02d}:{(total % 3600) // 60:02d}"


def normalize_timestamp(value: Any) -> tuple[datetime, bool]:
    """把原始时间戳归一化为 aware UTC，返回 (时间, 是否假设时区)。"""
    if isinstance(value, bool):
        raise ValueError(f"非法时间戳: {value!r}")
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc), False
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc), True
        return value.astimezone(timezone.utc), False
    text = str(value).strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    text = re.sub(r"^(\d{4}):(\d{2}):(\d{2})[ T]", r"\1-\2-\3 ", text)
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc), True
    return parsed.astimezone(timezone.utc), False


async def ingest_events(db: AsyncSession, events: list[dict]) -> int:
    """批量写入事件，返回写入条数。"""
    if not events:
        return 0
    rows = []
    for event in events:
        dt, assumed = normalize_timestamp(event["timestamp"])
        if assumed:
            source_tz = event.get("source_timezone") or "UTC"
        else:
            source_tz = event.get("source_timezone") or _offset_label(
                datetime.fromisoformat(
                    str(event["timestamp"]).strip().replace("Z", "+00:00").replace("z", "+00:00")
                )
                if not isinstance(event["timestamp"], (int, float))
                else dt
            )
        rows.append(
            {
                "case_id": event["case_id"],
                "evidence_id": event["evidence_id"],
                "source_tool": event["source_tool"],
                "event_type": event["event_type"],
                "timestamp": dt,
                "entity_type": event.get("entity_type", ""),
                "entity_value": event.get("entity_value", ""),
                "description": event.get("description", ""),
                "confidence": event.get("confidence", 1.0),
                "source_timezone": source_tz,
                "tz_assumed": assumed,
                "raw_ref": event.get("raw_ref", "{}"),
            }
        )
    await db.execute(insert(ForensicEvent), rows)
    await db.flush()
    return len(rows)


async def query_range(
    db: AsyncSession,
    case_id: int,
    start: datetime | None = None,
    end: datetime | None = None,
    sources: list[str] | None = None,
    types: list[str] | None = None,
    limit: int = 1000,
    offset: int = 0,
) -> list[ForensicEvent]:
    """按时间升序返回案件事件，支持范围与来源/类型过滤。"""
    stmt = select(ForensicEvent).where(ForensicEvent.case_id == case_id)
    if start is not None:
        stmt = stmt.where(ForensicEvent.timestamp >= start)
    if end is not None:
        stmt = stmt.where(ForensicEvent.timestamp <= end)
    if sources:
        stmt = stmt.where(ForensicEvent.source_tool.in_(sources))
    if types:
        stmt = stmt.where(ForensicEvent.event_type.in_(types))
    stmt = stmt.order_by(ForensicEvent.timestamp.asc(), ForensicEvent.id.asc())
    stmt = stmt.limit(limit).offset(offset)
    result = await db.execute(stmt)
    rows = list(result.scalars().all())
    # SQLite 读回为 naive，按项目约定统一解释为 UTC（不标记 dirty）
    for row in rows:
        if row.timestamp.tzinfo is None:
            attributes.set_committed_value(
                row, "timestamp", row.timestamp.replace(tzinfo=timezone.utc)
            )
    return rows
