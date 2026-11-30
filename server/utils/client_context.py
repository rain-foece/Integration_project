from fastapi import Request

from server.config import settings


def get_client_ip(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")
        forwarded = [item.strip() for item in forwarded if item.strip()]
        index = len(forwarded) - settings.TRUSTED_PROXY_COUNT
        if index >= 0:
            return forwarded[index]
    return request.client.host if request.client else "unknown"


def get_actor(request: Request) -> str:
    username = getattr(request.state, "username", None)
    if not username:
        raise RuntimeError("请求缺少可信身份，禁止写入审计日志")
    return username
