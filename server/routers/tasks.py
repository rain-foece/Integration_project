# 任务创建/查询/取消路由

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, ConfigDict, Field

from server.models import get_db, TaskStatus
from server.services import task_service
from server.routers.error_handlers import AppError
from server.integrity.seal import CaseSealedError
from server.middleware.rbac import require_roles
from server.utils.client_context import get_actor, get_client_ip

router = APIRouter(
    prefix="/tasks",
    tags=["任务管理"],
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)


# 创建任务请求
class TaskCreateRequest(BaseModel):
    case_id: int = Field(...)
    tool_name: str = Field(..., min_length=1, max_length=128)
    params: dict | None = Field(None)
    evidence_id: int | None = Field(None)


# 任务响应
class TaskResponse(BaseModel):
    id: int
    case_id: int
    evidence_id: int | None
    tool_name: str
    params: dict | None
    status: TaskStatus
    progress: int = 0
    result_path: str | None
    start_time: str | None
    end_time: str | None
    error_message: str | None
    created_at: str

    model_config = ConfigDict(from_attributes=True)


# 任务列表响应
class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int
    skip: int
    limit: int


# 创建取证任务，任务创建后异步执行
@router.post("", response_model=TaskResponse, status_code=201, dependencies=[Depends(require_roles("admin", "analyst"))])
async def create_task(
    body: TaskCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    try:
        task = await task_service.create_task(
            db=db,
            case_id=body.case_id,
            tool_name=body.tool_name,
            params=body.params,
            evidence_id=body.evidence_id,
            operator=get_actor(request),
            ip_address=get_client_ip(request),
        )
        return _task_to_response(task)
    except ValueError as e:
        raise AppError(code="TASK_CREATE_ERROR", message=str(e), status_code=400)
    except CaseSealedError as e:
        raise AppError(code="CASE_SEALED", message=str(e), status_code=409) from e


# 获取任务列表（分页）
@router.get("", response_model=TaskListResponse)
async def list_tasks(
    case_id: int | None = Query(None),
    status: TaskStatus | None = Query(None),
    tool_name: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    tasks, total = await task_service.list_tasks(
        db=db,
        case_id=case_id,
        status=status,
        tool_name=tool_name,
        skip=skip,
        limit=limit,
    )
    return TaskListResponse(
        items=[_task_to_response(t) for t in tasks],
        total=total,
        skip=skip,
        limit=limit,
    )


# 获取单个任务详情
@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
):
    task = await task_service.get_task(db=db, task_id=task_id)
    if not task:
        raise AppError(code="TASK_NOT_FOUND", message=f"任务不存在: task_id={task_id}", status_code=404)
    return _task_to_response(task)


# 取消任务（仅 pending/running 状态可取消）
@router.post("/{task_id}/cancel", dependencies=[Depends(require_roles("admin", "analyst"))])
async def cancel_task(
    task_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    try:
        success = await task_service.cancel_task(
            db=db,
            task_id=task_id,
            operator=get_actor(request),
            ip_address=get_client_ip(request),
        )
    except CaseSealedError as e:
        raise AppError(code="CASE_SEALED", message=str(e), status_code=409) from e
    if not success:
        raise AppError(
            code="TASK_CANCEL_FAILED",
            message=f"任务取消失败: task_id={task_id}（可能不存在或状态不允许取消）",
            status_code=400,
        )
    return {"message": "任务已取消"}


def _task_to_response(task) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        case_id=task.case_id,
        evidence_id=task.evidence_id,
        tool_name=task.tool_name,
        params=task.params,
        status=task.status,
        progress=getattr(task, 'progress', 0),
        result_path=task.result_path,
        start_time=task.start_time.isoformat() if task.start_time else None,
        end_time=task.end_time.isoformat() if task.end_time else None,
        error_message=task.error_message,
        created_at=task.created_at.isoformat() if task.created_at else "",
    )
