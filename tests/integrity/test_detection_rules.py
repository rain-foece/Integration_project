"""阶段三 3-4：AF-01..AF-08 反取证检测规则测试。"""

from datetime import datetime, timedelta, timezone

import pytest

from server.models.event import ForensicEvent
from server.services.detection.engine import run_detection
from server.services.detection.rules import RULES

UTC = timezone.utc
NOW = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)


def ev(case_id=1, evidence_id=1, tool="exiftool", etype="file_modified", ts=NOW,
       entity="/a", tz="UTC", assumed=False, confidence=1.0, id_=None):
    e = ForensicEvent(
        case_id=case_id, evidence_id=evidence_id, source_tool=tool, event_type=etype,
        timestamp=ts, entity_type="file", entity_value=entity, description="",
        confidence=confidence, source_timezone=tz, tz_assumed=assumed,
    )
    e.id = id_
    return e


def check(rule_id, events):
    rule = next(r for r in RULES if r.rule_id == rule_id)
    return rule.check(events, NOW)


def test_af01_timestamp_inversion():
    created = ev(etype="file_created", ts=NOW, entity="/a", id_=1)
    modified = ev(etype="file_modified", ts=NOW - timedelta(days=1), entity="/a", id_=2)
    assert len(check("AF-01", [created, modified])) == 1
    ok = ev(etype="file_modified", ts=NOW + timedelta(days=1), entity="/a", id_=3)
    assert check("AF-01", [created, ok]) == []


def test_af02_timestomping_identical_round_seconds():
    ts = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    a = ev(etype="file_created", ts=ts, entity="/a", id_=1)
    b = ev(etype="file_modified", ts=ts, entity="/a", id_=2)
    assert len(check("AF-02", [a, b])) == 1
    c = ev(etype="file_modified", ts=ts.replace(microsecond=123456), entity="/a", id_=3)
    assert check("AF-02", [a, c]) == []


def test_af03_mixed_timezone_offsets():
    events = [ev(tz="UTC", id_=1), ev(tz="+08:00", id_=2)]
    assert len(check("AF-03", events)) == 1
    assert check("AF-03", [ev(tz="UTC", id_=1), ev(tz="UTC", id_=2)]) == []


def test_af04_future_timestamp_with_drift_tolerance():
    assert len(check("AF-04", [ev(ts=NOW + timedelta(minutes=6), id_=1)])) == 1
    assert check("AF-04", [ev(ts=NOW + timedelta(minutes=4), id_=1)]) == []


def test_af05_epoch_zero():
    assert len(check("AF-05", [ev(ts=datetime(1970, 1, 1, tzinfo=UTC), id_=1)])) == 1
    assert check("AF-05", [ev(ts=NOW, id_=1)]) == []


def test_af06_log_gap_over_30_days():
    events = [ev(ts=NOW, id_=1), ev(ts=NOW + timedelta(days=31), id_=2)]
    assert len(check("AF-06", events)) == 1
    assert check("AF-06", [ev(ts=NOW, id_=1), ev(ts=NOW + timedelta(days=29), id_=2)]) == []


def test_af07_cloned_second_threshold():
    cloned = [
        ev(ts=NOW.replace(microsecond=0), evidence_id=1 + (i % 2), id_=i)
        for i in range(50)
    ]
    assert len(check("AF-07", cloned)) == 1
    assert check("AF-07", cloned[:49]) == []


def test_af08_sequence_versus_time_reversals():
    events = []
    for i in range(5):
        events.append(ev(ts=NOW - timedelta(minutes=i), id_=i + 1))
    assert len(check("AF-08", events)) == 1
    ordered = [ev(ts=NOW + timedelta(minutes=i), id_=i + 1) for i in range(5)]
    assert check("AF-08", ordered) == []


def test_rule_registry_has_eight_rules():
    assert [r.rule_id for r in RULES] == [f"AF-{i:02d}" for i in range(1, 9)]


@pytest.mark.asyncio
async def test_run_detection_persists_findings_and_downgrades(db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from server.models.event import AFFinding
    from server.services.timeline_service import ingest_events, query_range

    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    ts = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    events = [
        {"case_id": 1, "evidence_id": 1, "source_tool": "exiftool", "event_type": "file_created",
         "timestamp": ts.isoformat(), "entity_value": "/a"},
        {"case_id": 1, "evidence_id": 1, "source_tool": "exiftool", "event_type": "file_modified",
         "timestamp": (ts - timedelta(days=1)).isoformat(), "entity_value": "/a"},
    ]
    async with factory() as session:
        await ingest_events(session, events)
        await session.commit()

    async with factory() as session:
        report = await run_detection(session, 1, now=NOW)
        await session.commit()
        assert report["downgraded"] == 2
        findings = (await session.execute(
            __import__("sqlalchemy").select(AFFinding)
        )).scalars().all()
        assert {f.rule_id for f in findings} == {"AF-01"}
        assert "AF-01" in findings[0].explanation
        rows = await query_range(session, 1)
        assert all(r.confidence == pytest.approx(0.3) for r in rows)
