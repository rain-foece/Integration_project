from starlette.requests import Request

from server.config import settings
from server.utils.client_context import get_client_ip


def make_request(forwarded=None):
    headers = []
    if forwarded is not None:
        headers.append((b"x-forwarded-for", forwarded.encode()))
    scope = {"type": "http", "headers": headers, "client": ("127.0.0.1", 1234)}
    return Request(scope)


def test_proxy_header_ignored_by_default(monkeypatch):
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", False)
    assert get_client_ip(make_request("6.6.6.6")) == "127.0.0.1"


def test_single_trusted_proxy_uses_rightmost_forwarded_address(monkeypatch):
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", True)
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)
    assert get_client_ip(make_request("1.1.1.1, 2.2.2.2")) == "2.2.2.2"
