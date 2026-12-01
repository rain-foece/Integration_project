"""阶段三 3-1：统一事件模型与时间线存储层测试。"""

import time
from datetime import datetime, timedelta, timezone

import pytest

from server.services.timeline_service import (
    ingest_events,
    normalize_timestamp,
    query_range,
)

UTC = timezone.utc


def raw_event(case_id, evidence_id, ts, tool="exiftool", event_type="file_created", **kw):
    payload = {
        "case_id": case_id,
        "evidence_id": evidence_id,
        "source_tool": tool,
        "event_type": event_type,
        "timestamp": ts,
        "entity_type": "file",
        "entity_value": kw.get("entity_value", "/data/a.jpg"),
        "description": kw.get("description", "desc"),
        "confidence": kw.get("confidence", 1.0),
        "raw_ref": kw.get("raw_ref", "{}"),
    }
    payload.update(kw)
    return payload


@pytest.mark.asyncio
async def test_ingest_returns_count_and_query_is_ascending(db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    events = [
        raw_event(1, 1, (base + timedelta(minutes=i)).isoformat())
        for i in reversed(range(100))
    ]
    async with factory() as session:
        count = await ingest_events(session, events)
        await session.commit()
    assert count == 100

    async with factory() as session:
        rows = await query_range(session, 1)
    assert len(rows) == 100
    stamps = [r.timestamp for r in rows]
    assert stamps == sorted(stamps)
    assert stamps[0] == base
    assert stamps[-1] == base + timedelta(minutes=99)


@pytest.mark.asyncio
async def test_range_and_source_filters(db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    events = [
        raw_event(1, 1, (base + timedelta(minutes=i)).isoformat(), tool="exiftool")
        for i in range(10)
    ] + [
        raw_event(1, 2, (base + timedelta(minutes=i)).isoformat(), tool="wireshark")
        for i in range(10, 20)
    ] + [
        raw_event(2, 3, (base + timedelta(minutes=i)).isoformat())
        for i in range(20, 30)
    ]
    async with factory() as session:
        await ingest_events(session, events)
        await session.commit()

    async with factory() as session:
        window = await query_range(
            session, 1,
            start=base + timedelta(minutes=5),
            end=base + timedelta(minutes=12),
        )
        assert [r.timestamp for r in window] == [
            base + timedelta(minutes=i) for i in range(5, 13)
        ]

        only_ws = await query_range(session, 1, sources=["wireshark"])
        assert len(only_ws) == 10
        assert {r.source_tool for r in only_ws} == {"wireshark"}

        other_case = await query_range(session, 2)
        assert len(other_case) == 10


def test_normalize_timestamp_naive_is_utc_and_flagged():
    dt, assumed = normalize_timestamp("2026-01-02 03:04:05")
    assert dt == datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert assumed is True


def test_normalize_timestamp_offset_converts_to_utc():
    dt, assumed = normalize_timestamp("2026-01-02T03:04:05+08:00")
    assert dt == datetime(2026, 1, 1, 19, 4, 5, tzinfo=UTC)
    assert assumed is False


def test_normalize_timestamp_epoch_seconds():
    dt, assumed = normalize_timestamp(1767322800)
    assert dt == datetime.fromtimestamp(1767322800, tz=UTC)
    assert assumed is False


@pytest.mark.asyncio
async def test_ingest_keeps_source_timezone(db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as session:
        await ingest_events(
            session,
            [raw_event(1, 1, "2026-01-02T03:04:05+08:00"), raw_event(1, 1, "2026-01-02 03:04:05")],
        )
        await session.commit()
        rows = await query_range(session, 1)
    by_assumed = {r.tz_assumed: r for r in rows}
    assert by_assumed[False].source_timezone == "+08:00"
    assert by_assumed[True].source_timezone == "UTC"


@pytest.mark.asyncio
async def test_range_query_under_500ms_with_100k_events(db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    events = [
        raw_event(1, 1, (base + timedelta(seconds=i)).isoformat())
        for i in range(100_000)
    ]
    async with factory() as session:
        await ingest_events(session, events)
        await session.commit()

    async with factory() as session:
        started = time.perf_counter()
        rows = await query_range(
            session, 1,
            start=base + timedelta(seconds=50_000),
            end=base + timedelta(seconds=50_100),
        )
        elapsed = time.perf_counter() - started
    assert len(rows) == 101
    assert elapsed < 0.5
