from fastapi import Request

from server.routers.error_handlers import AppError
from server.utils.client_context import get_actor

ROLE_LEVELS = {"viewer": 1, "analyst": 2, "admin": 3}


def require_roles(*roles: str):
    allowed = set(roles)

    async def dependency(request: Request):
        role = getattr(request.state, "role", "")
        if role not in ROLE_LEVELS or role not in allowed:
            raise AppError(
                code="FORBIDDEN",
                message="当前角色无权执行此操作",
                status_code=403,
            )
        return {"username": get_actor(request), "role": role}

    return dependency
