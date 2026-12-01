"""反取证检测引擎：对案件事件执行全部规则并持久化命中。"""

import json
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from server.models.event import AFFinding
from server.services.detection.rules import RULES
from server.services.timeline_service import query_range

DOWNGRADED_CONFIDENCE = 0.3


async def run_detection(db: AsyncSession, case_id: int, now: datetime | None = None) -> dict:
    """执行 AF-01..AF-08，写入 af_findings 并降级命中事件置信度。"""
    if now is None:
        now = datetime.now(timezone.utc)
    events = await query_range(db, case_id, limit=1_000_000)
    findings_payload = []
    downgraded: set[int] = set()
    for rule in RULES:
        for finding in rule.check(events, now):
            db.add(AFFinding(
                case_id=case_id,
                rule_id=rule.rule_id,
                evidence_id=finding.evidence_id,
                event_ids=json.dumps(finding.event_ids),
                severity=rule.severity,
                explanation=finding.explanation,
                created_at=now,
            ))
            findings_payload.append({
                "rule_id": rule.rule_id,
                "severity": rule.severity,
                "explanation": finding.explanation,
                "event_ids": finding.event_ids,
            })
            downgraded.update(finding.event_ids)
    if downgraded:
        for event in events:
            if event.id in downgraded:
                event.confidence = DOWNGRADED_CONFIDENCE
        await db.flush()
    return {"findings": findings_payload, "downgraded": len(downgraded)}
