from sqlalchemy import select

from launcher.bootstrap import ensure_local_secret
from server.models.user import User
from server.services.auth_service import authenticate_user


def test_bootstrap_generates_persistent_secret(tmp_path, monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    secret_file = tmp_path / ".jwt_secret"
    first = ensure_local_secret(tmp_path)
    second = ensure_local_secret(tmp_path)
    assert first == second
    assert len(first) >= 32
    assert secret_file.exists()


async def test_create_admin_cli_creates_usable_admin(db_engine):
    from server.cli import create_admin
    from sqlalchemy.ext.asyncio import async_sessionmaker
    factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async def run():
        await create_admin(factory, "root", "strong-password")
        async with factory() as db:
            user = (await db.execute(select(User).where(User.username == "root"))).scalar_one()
            assert user.role == "admin"
            assert await authenticate_user(db, "root", "strong-password") is not None

    await run()
