import os
import secrets
from pathlib import Path

import pytest

os.environ["RUN_MODE"] = "web"
os.environ["JWT_SECRET"] = "test-only-secret-key-with-at-least-32-bytes"
os.environ["DB_PATH"] = str(Path(__file__).parent / "unused.db")
os.environ["STORAGE_ROOT"] = str(Path(__file__).parent / "storage")

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from server.main import app
from server.models import get_db
from server.models.database import Base
from server.services.auth_service import create_token


@pytest.fixture
async def db_engine(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def client(db_engine, tmp_path):
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async def override_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_db
    from server.config import settings
    old_storage = settings.STORAGE_ROOT
    old_max = settings.MAX_UPLOAD_SIZE
    settings.STORAGE_ROOT = str(tmp_path / "storage")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    settings.STORAGE_ROOT = old_storage
    settings.MAX_UPLOAD_SIZE = old_max
    app.dependency_overrides.clear()


def auth_headers(role="analyst", username=None):
    username = username or f"test-{role}"
    return {"Authorization": f"Bearer {create_token({'sub': '1', 'username': username, 'role': role})}"}


@pytest.fixture
def admin_headers():
    return auth_headers("admin")


@pytest.fixture
def analyst_headers():
    return auth_headers("analyst")


@pytest.fixture
def viewer_headers():
    return auth_headers("viewer")
