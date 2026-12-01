"""时间线查询 API。"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from server.models import get_db
from server.models.event import AFFinding
from server.middleware.rbac import require_roles
from server.services.timeline_service import query_range

router = APIRouter(
    prefix="/cases",
    tags=["时间线"],
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


@router.get("/{case_id}/timeline")
async def get_timeline(
    case_id: int,
    start: str | None = None,
    end: str | None = None,
    sources: str | None = None,
    types: str | None = None,
    limit: int = Query(1000, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    events = await query_range(
        db,
        case_id,
        start=_parse(start),
        end=_parse(end),
        sources=sources.split(",") if sources else None,
        types=types.split(",") if types else None,
        limit=limit,
        offset=offset,
    )
    findings_result = await db.execute(
        select(AFFinding).where(AFFinding.case_id == case_id).order_by(AFFinding.id)
    )
    findings = findings_result.scalars().all()
    return {
        "events": [
            {
                "id": e.id,
                "evidence_id": e.evidence_id,
                "source_tool": e.source_tool,
                "event_type": e.event_type,
                "timestamp": e.timestamp.isoformat(),
                "entity_type": e.entity_type,
                "entity_value": e.entity_value,
                "description": e.description,
                "confidence": e.confidence,
                "source_timezone": e.source_timezone,
                "tz_assumed": e.tz_assumed,
            }
            for e in events
        ],
        "findings": [
            {
                "id": f.id,
                "rule_id": f.rule_id,
                "severity": f.severity,
                "explanation": f.explanation,
                "event_ids": f.event_ids,
            }
            for f in findings
        ],
    }
