import pytest
from sqlalchemy import func, select, text

from server.models.user import User


DESKTOP_HEADERS = {
    "Host": "127.0.0.1:8000",
    "Origin": "http://127.0.0.1:8000",
    "X-Setup-Token": "test-desktop-setup-token",
}


@pytest.fixture
def desktop_settings(monkeypatch):
    from server.config import settings

    monkeypatch.setattr(settings, "RUN_MODE", "desktop")
    monkeypatch.setitem(settings.__dict__, "DESKTOP_SETUP_TOKEN", DESKTOP_HEADERS["X-Setup-Token"])
    return settings


async def test_desktop_first_run_creates_admin_and_then_locks_setup(client, desktop_settings):
    status = await client.get("/api/v1/auth/status", headers={"Host": DESKTOP_HEADERS["Host"]})
    assert status.status_code == 200
    assert status.json() == {"needs_setup": True}

    response = await client.post(
        "/api/v1/auth/setup",
        headers=DESKTOP_HEADERS,
        json={"username": "admin", "password": "strong-password-123"},
    )
    assert response.status_code == 201
    assert response.json()["role"] == "admin"
    assert desktop_settings.DESKTOP_SETUP_TOKEN == ""

    login = await client.post(
        "/api/v1/auth/login",
        headers={"Host": DESKTOP_HEADERS["Host"], "Origin": DESKTOP_HEADERS["Origin"]},
        json={"username": "admin", "password": "strong-password-123"},
    )
    assert login.status_code == 200

    status = await client.get("/api/v1/auth/status", headers={"Host": DESKTOP_HEADERS["Host"]})
    assert status.json() == {"needs_setup": False}
    locked = await client.post(
        "/api/v1/auth/setup",
        headers=DESKTOP_HEADERS,
        json={"username": "attacker", "password": "another-password-123"},
    )
    assert locked.status_code == 403
    assert locked.json()["error"]["code"] == "SETUP_TOKEN_INVALID"


async def test_web_mode_never_exposes_first_run_setup(client, monkeypatch):
    from server.config import settings

    monkeypatch.setattr(settings, "RUN_MODE", "web")
    status = await client.get("/api/v1/auth/status")
    assert status.json() == {"needs_setup": False}
    response = await client.post(
        "/api/v1/auth/setup",
        json={"username": "attacker", "password": "another-password-123"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "DESKTOP_ONLY"


async def test_first_run_rejects_weak_password_without_creating_user(client, desktop_settings, db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    response = await client.post(
        "/api/v1/auth/setup",
        headers=DESKTOP_HEADERS,
        json={"username": "admin", "password": "short"},
    )
    assert response.status_code == 422
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 0


async def test_desktop_rejects_cross_origin_setup(client, desktop_settings, db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    headers = {**DESKTOP_HEADERS, "Origin": "https://attacker.example"}
    response = await client.post(
        "/api/v1/auth/setup",
        headers=headers,
        json={"username": "attacker", "password": "another-password-123"},
    )
    assert response.status_code == 403
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 0


async def test_desktop_rejects_untrusted_host(client, desktop_settings):
    response = await client.get("/api/v1/auth/status", headers={"Host": "attacker.example"})
    assert response.status_code == 403


async def test_desktop_setup_requires_one_time_token(client, desktop_settings, db_engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    headers = {key: value for key, value in DESKTOP_HEADERS.items() if key != "X-Setup-Token"}
    response = await client.post(
        "/api/v1/auth/setup",
        headers=headers,
        json={"username": "attacker", "password": "another-password-123"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SETUP_TOKEN_INVALID"
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 0


async def test_setup_sentinel_blocks_initialization_without_users(client, desktop_settings, db_engine):
    async with db_engine.begin() as conn:
        await conn.execute(text("CREATE TABLE IF NOT EXISTS setup_state (id INTEGER PRIMARY KEY)"))
        await conn.execute(text("INSERT OR REPLACE INTO setup_state (id) VALUES (1)"))
    response = await client.post(
        "/api/v1/auth/setup",
        headers=DESKTOP_HEADERS,
        json={"username": "admin", "password": "strong-password-123"},
    )
    assert response.status_code == 409
