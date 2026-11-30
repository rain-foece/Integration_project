# JWT 认证中间件，仅在网页模式下生效

from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from server.services.auth_service import decode_token


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        public_paths = {"/health", "/", "/login.html", "/docs", "/redoc", "/openapi.json"}
        if request.method == "GET" and path in public_paths:
            return await call_next(request)

        if path == "/api/v1/auth/login" and request.method == "POST":
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "UNAUTHORIZED", "message": "请先登录"}},
            )

        payload = decode_token(auth_header[7:])
        if payload is None or not payload.get("sub") or not payload.get("username"):
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "TOKEN_INVALID", "message": "登录已过期，请重新登录"}},
            )

        try:
            request.state.user_id = int(payload["sub"])
        except (TypeError, ValueError):
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "TOKEN_INVALID", "message": "登录凭证无效"}},
            )
        request.state.username = payload["username"]
        request.state.role = payload.get("role", "")
        return await call_next(request)