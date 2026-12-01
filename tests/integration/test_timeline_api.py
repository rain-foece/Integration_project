"""阶段三 3-5：时间线 API 测试。"""

from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import auth_headers

UTC = timezone.utc


async def _create_case(client, number="TL-2026-001"):
    response = await client.post(
        "/api/v1/cases",
        headers=auth_headers("admin"),
        json={"case_number": number, "name": "timeline-case"},
    )
    assert response.status_code == 201
    return response.json()["id"]


async def _seed_events(db_engine, case_id, count=3):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from server.services.timeline_service import ingest_events

    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    base = datetime(2026, 3, 1, tzinfo=UTC)
    events = [
        {
            "case_id": case_id,
            "evidence_id": 1,
            "source_tool": "exiftool" if i % 2 else "wireshark",
            "event_type": "file_modified" if i % 2 else "network_packet",
            "timestamp": (base + timedelta(minutes=i)).isoformat(),
            "entity_value": f"/e{i}",
        }
        for i in range(count)
    ]
    async with factory() as session:
        await ingest_events(session, events)
        await session.commit()


@pytest.mark.asyncio
async def test_timeline_requires_auth(client, db_engine):
    case_id = await _create_case(client)
    response = await client.get(f"/api/v1/cases/{case_id}/timeline")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_timeline_returns_ascending_events_and_findings(client, db_engine):
    case_id = await _create_case(client)
    await _seed_events(db_engine, case_id)
    response = await client.get(
        f"/api/v1/cases/{case_id}/timeline", headers=auth_headers("analyst")
    )
    assert response.status_code == 200
    body = response.json()
    stamps = [item["timestamp"] for item in body["events"]]
    assert stamps == sorted(stamps)
    assert len(stamps) == 3
    assert "findings" in body


@pytest.mark.asyncio
async def test_timeline_source_filter(client, db_engine):
    case_id = await _create_case(client, number="TL-2026-002")
    await _seed_events(db_engine, case_id, count=4)
    response = await client.get(
        f"/api/v1/cases/{case_id}/timeline",
        params={"sources": "wireshark"},
        headers=auth_headers("analyst"),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["events"]
    assert {item["source_tool"] for item in body["events"]} == {"wireshark"}


@pytest.mark.asyncio
async def test_timeline_readable_after_seal(client, db_engine):
    case_id = await _create_case(client, number="TL-2026-003")
    await _seed_events(db_engine, case_id)
    sealed = await client.post(
        f"/api/v1/cases/{case_id}/seal", headers=auth_headers("admin")
    )
    assert sealed.status_code == 200
    response = await client.get(
        f"/api/v1/cases/{case_id}/timeline", headers=auth_headers("viewer")
    )
    assert response.status_code == 200
    assert len(response.json()["events"]) == 3
