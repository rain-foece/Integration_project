from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx
from cryptography.exceptions import InvalidSignature
from rfc3161_client import HashAlgorithm, PKIStatus, TimestampRequestBuilder, decode_timestamp_response

from server.config import settings
from verifier.tsa import verify_timestamp_token


@dataclass(frozen=True)
class TimestampResult:
    status: str
    token_hex: str | None = None
    serial_number: str | None = None
    issued_at: str | None = None
    error: str | None = None
    verified: bool = False
    ca_pem: str | None = None


def _local(error: str) -> TimestampResult:
    return TimestampResult("local", error=error, issued_at=datetime.now(timezone.utc).isoformat())


def request_timestamp(data: bytes, tsa_url: str | None = None, timeout: float = 5.0) -> TimestampResult:
    url = tsa_url if tsa_url is not None else settings.TSA_URL
    if not url:
        return _local("未配置 TSA_URL")
    if not url.startswith(("http://", "https://")):
        return _local("TSA_URL 必须是 HTTP(S) 地址")
    ca_path = Path(settings.TSA_CA_CERT) if settings.TSA_CA_CERT else None
    if ca_path is None or not ca_path.is_file():
        return _local("未配置可信 TSA CA 证书")
    try:
        request = (
            TimestampRequestBuilder().data(data).hash_algorithm(HashAlgorithm.SHA256)
            .cert_request(cert_request=True).build()
        )
        response = httpx.post(
            url, content=request.as_bytes(), timeout=timeout,
            headers={"Content-Type": "application/timestamp-query"},
        )
        response.raise_for_status()
        decoded = decode_timestamp_response(response.content)
        if decoded.status != PKIStatus.GRANTED:
            return _local(f"TSA 拒绝请求: {decoded.status}")
        ca_pem = ca_path.read_bytes()
        serial, issued_at = verify_timestamp_token(response.content, data, ca_pem)
        return TimestampResult(
            status="tsa", token_hex=response.content.hex(), serial_number=serial,
            issued_at=issued_at, verified=True, ca_pem=ca_pem.decode("utf-8"),
        )
    except (httpx.HTTPError, ValueError, InvalidSignature, OSError) as exc:
        return _local(f"TSA 时间戳不可用: {exc}")
    except Exception as exc:
        return _local(f"TSA 响应验证失败: {type(exc).__name__}: {exc}")
