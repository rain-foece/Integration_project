# 用户认证路由：注册、登录

import asyncio
import hmac
import os
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from server.config import settings
from server.models import get_db
from server.models.setup_state import SetupState
from server.models.user import User
from server.services.auth_service import register_user, authenticate_user, create_token
from server.routers.error_handlers import AppError
from server.services.logging import get_logger
from server.middleware.rbac import require_roles

logger = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["认证"])
_setup_lock = asyncio.Lock()


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)
    email: str | None = None
    role: Literal["viewer", "analyst", "admin"] = "viewer"


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class SetupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=12, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


@router.get("/status")
async def setup_status(db: AsyncSession = Depends(get_db)):
    needs_setup = False
    if settings.RUN_MODE == "desktop":
        user_count = await db.scalar(select(func.count()).select_from(User))
        setup_done = await db.scalar(select(SetupState.id).where(SetupState.id == 1))
        needs_setup = user_count == 0 and setup_done is None
    return {"needs_setup": needs_setup}


@router.post("/setup", response_model=TokenResponse, status_code=201)
async def setup_admin(body: SetupRequest, request: Request, db: AsyncSession = Depends(get_db)):
    if settings.RUN_MODE != "desktop":
        raise AppError(code="DESKTOP_ONLY", message="首次初始化仅限桌面模式", status_code=403)

    expected_token = settings.DESKTOP_SETUP_TOKEN
    provided_token = request.headers.get("X-Setup-Token", "")
    if not expected_token or not hmac.compare_digest(expected_token, provided_token):
        raise AppError(code="SETUP_TOKEN_INVALID", message="初始化凭证无效，请重新启动程序", status_code=403)

    try:
        async with _setup_lock:
            user_count = await db.scalar(select(func.count()).select_from(User))
            setup_done = await db.scalar(select(SetupState.id).where(SetupState.id == 1))
            if user_count or setup_done is not None:
                raise AppError(code="SETUP_COMPLETE", message="管理员已初始化，请直接登录", status_code=409)
            await db.execute(insert(SetupState).values(id=1))
            await db.flush()
            user = await register_user(db, body.username, body.password, role="admin")
            await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(code="SETUP_COMPLETE", message="管理员已初始化，请直接登录", status_code=409) from exc

    settings.DESKTOP_SETUP_TOKEN = ""
    os.environ.pop("DESKTOP_SETUP_TOKEN", None)
    token = create_token({"sub": str(user.id), "username": user.username, "role": user.role})
    logger.info(f"桌面首次初始化管理员 username={user.username}")
    return TokenResponse(access_token=token, username=user.username, role=user.role)


@router.post("/register", response_model=TokenResponse, status_code=201, dependencies=[Depends(require_roles("admin"))])
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    try:
        user = await register_user(db, body.username, body.password, body.email, role=body.role)
    except ValueError as e:
        raise AppError(code="USER_EXISTS", message=str(e), status_code=409)
    token = create_token({"sub": str(user.id), "username": user.username, "role": user.role})
    logger.info(f"新用户注册 username={user.username}")
    return TokenResponse(access_token=token, username=user.username, role=user.role)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await authenticate_user(db, body.username, body.password)
    if not user:
        raise AppError(code="AUTH_FAILED", message="用户名或密码错误", status_code=401)
    token = create_token({"sub": str(user.id), "username": user.username, "role": user.role})
    logger.info(f"用户登录 username={user.username}")
    return TokenResponse(access_token=token, username=user.username, role=user.role)