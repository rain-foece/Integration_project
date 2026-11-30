import asyncio

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from server.models.case import Case
from server.models.task import Task, TaskStatus
from server.services import task_service


async def test_cancel_running_task_uses_cancelled_status(db_engine):
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        case = Case(case_number="CANCEL-1", name="取消测试")
        db.add(case)
        await db.flush()
        task = Task(case_id=case.id, tool_name="john", status=TaskStatus.RUNNING)
        db.add(task)
        await db.flush()
        task_id = task.id
        await db.commit()

    blocker = asyncio.create_task(asyncio.sleep(60))
    task_service._running_tasks[task_id] = blocker
    async with factory() as db:
        assert await task_service.cancel_task(db, task_id) is True
        await db.commit()
        refreshed = await db.get(Task, task_id)
        assert refreshed.status == TaskStatus.CANCELLED
    assert blocker.cancelled()


async def test_task_service_does_not_accept_celery_task_id(db_engine):
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        case = Case(case_number="CANCEL-2", name="取消测试")
        db.add(case)
        await db.flush()
        task = Task(case_id=case.id, tool_name="john", status=TaskStatus.RUNNING)
        db.add(task)
        await db.flush()
        task_id = task.id
        await db.commit()
    async with factory() as db:
        with pytest.raises(TypeError):
            await task_service.update_task_status(db, task_id, TaskStatus.CANCELLED, celery_task_id="legacy")
