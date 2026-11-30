import argparse
import asyncio
import getpass
from pathlib import Path

from launcher.bootstrap import ensure_local_secret

ensure_local_secret(Path(__file__).resolve().parent.parent)

from server.models.database import async_session_factory, init_db, close_db
from server.services.auth_service import register_user


async def create_admin(session_factory, username: str, password: str) -> None:
    if len(password) < 12:
        raise ValueError("管理员密码至少 12 个字符")
    async with session_factory() as db:
        try:
            await register_user(db, username, password, role="admin")
            await db.commit()
        except Exception:
            await db.rollback()
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description="取证平台管理员初始化")
    parser.add_argument("--username", required=True)
    args = parser.parse_args()
    password = getpass.getpass("管理员密码（至少 12 个字符）: ")
    if password != getpass.getpass("再次输入密码: "):
        parser.error("两次输入的密码不一致")
    async def run():
        await init_db()
        try:
            await create_admin(async_session_factory, args.username, password)
        finally:
            await close_db()

    asyncio.run(run())
    print(f"管理员 {args.username} 已创建")


if __name__ == "__main__":
    main()
