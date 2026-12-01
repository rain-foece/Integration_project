# JWT 认证中间件，仅在网页模式下生效

from urllib.parse import urlsplit

from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from server.config import settings
from server.services.auth_service import decode_token


def _desktop_origin_allowed(request: Request) -> bool:
    host = request.headers.get("host", "")
    try:
        parsed_host = urlsplit(f"//{host}")
        parsed_host.hostname
    except ValueError:
        return False
    if parsed_host.hostname not in {"127.0.0.1", "localhost"} or parsed_host.username or parsed_host.password:
        return False
    origin = request.headers.get("origin")
    if origin:
        try:
            parsed_origin = urlsplit(origin)
        except ValueError:
            return False
        if parsed_origin.scheme != "http" or parsed_origin.netloc.lower() != host.lower():
            return False
    return request.headers.get("sec-fetch-site") != "cross-site"


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if settings.RUN_MODE == "desktop" and not _desktop_origin_allowed(request):
            return JSONResponse(
                status_code=403,
                content={"error": {"code": "DESKTOP_ORIGIN_REJECTED", "message": "拒绝非本机桌面请求"}},
            )
        path = request.url.path
        public_paths = {"/health", "/", "/login.html", "/docs", "/redoc", "/openapi.json"}
        if request.method == "GET" and path in public_paths:
            return await call_next(request)

        public_auth_paths = {"/api/v1/auth/login", "/api/v1/auth/status", "/api/v1/auth/setup"}
        if path in public_auth_paths and request.method in {"GET", "POST"}:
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