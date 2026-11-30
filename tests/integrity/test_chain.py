import asyncio

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from server.integrity.chain import append_audit_log, verify_chain
from server.models.audit_log import AuditLog
from server.models.database import Base


async def make_engine(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'chain.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine


async def test_thousand_record_chain_and_first_break(tmp_path):
    engine = await make_engine(tmp_path)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        for index in range(1000):
            await append_audit_log(db, 1, "event", {"index": index, "nested": {"b": 2, "a": 1}}, "analyst", "127.0.0.1")
        records = (await db.execute(select(AuditLog).order_by(AuditLog.seq))).scalars().all()
        assert verify_chain(records).valid
        records[450].action = "tampered"
        result = verify_chain(records)
        assert not result.valid
        assert result.first_broken_seq == 451
    await engine.dispose()


async def test_audit_records_cannot_be_updated_or_deleted(tmp_path):
    engine = await make_engine(tmp_path)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        await append_audit_log(db, 1, "created", {}, "admin", "127.0.0.1")
        await db.commit()
        with pytest.raises((IntegrityError, OperationalError), match="append"):
            await db.execute(text("UPDATE audit_logs SET action='changed'"))
        await db.rollback()
        with pytest.raises((IntegrityError, OperationalError), match="append"):
            await db.execute(text("DELETE FROM audit_logs"))
    await engine.dispose()


async def test_concurrent_appends_have_unique_sequence(tmp_path):
    engine = await make_engine(tmp_path)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def append_one(index):
        for _ in range(5):
            try:
                async with factory() as db:
                    await append_audit_log(db, 1, "parallel", {"index": index}, "admin", "127.0.0.1")
                    await db.commit()
                return
            except (IntegrityError, OperationalError):
                pass
        raise AssertionError("concurrent append did not recover")

    await asyncio.gather(*(append_one(i) for i in range(10)))
    async with factory() as db:
        records = (await db.execute(select(AuditLog).order_by(AuditLog.seq))).scalars().all()
        assert [r.seq for r in records] == list(range(1, 11))
        assert verify_chain(records).valid
    await engine.dispose()
