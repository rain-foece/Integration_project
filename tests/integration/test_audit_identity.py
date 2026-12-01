import pytest
from pydantic import ValidationError
from sqlalchemy import select

from server.config import Settings, settings
from server.models.audit_log import AuditLog


async def create_case(client, headers):
    response = await client.post(
        "/api/v1/cases",
        headers=headers,
        json={"case_number": "CASE-001", "name": "测试案件"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_audit_operator_uses_jwt_identity_not_forwarded_header(client, db_engine, analyst_headers):
    case = await create_case(client, analyst_headers)
    from sqlalchemy.ext.asyncio import async_sessionmaker
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        logs = (await db.execute(select(AuditLog).where(AuditLog.case_id == case["id"]))).scalars().all()
    assert len(logs) == 1
    assert logs[0].operator == "test-analyst"
    assert logs[0].ip_address != "6.6.6.6"


async def test_desktop_mode_does_not_bypass_authentication(client, monkeypatch):
    monkeypatch.setattr(settings, "RUN_MODE", "desktop")
    response = await client.get("/api/v1/cases", headers={"Host": "127.0.0.1:8000"})
    assert response.status_code == 401


@pytest.mark.parametrize("secret", ["", "short", "change-me-in-production-use-a-random-string", "change-this-to-a-random-string-in-production"])
def test_web_settings_reject_weak_jwt_secret(secret):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, RUN_MODE="web", JWT_SECRET=secret)


async def test_client_ip_ignores_untrusted_forwarded_header(client, db_engine, analyst_headers):
    headers = {**analyst_headers, "X-Forwarded-For": "6.6.6.6"}
    case = await create_case(client, headers)
    from sqlalchemy.ext.asyncio import async_sessionmaker
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        log = (await db.execute(select(AuditLog).where(AuditLog.case_id == case["id"]))).scalar_one()
    assert log.ip_address != "6.6.6.6"
