import os
import secrets
from pathlib import Path


def ensure_local_secret(root: str | Path) -> str:
    configured = os.environ.get("JWT_SECRET")
    if configured:
        if len(configured) < 32:
            raise RuntimeError("JWT_SECRET 长度至少为 32 字符")
        return configured
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    secret_file = root / ".jwt_secret"
    if secret_file.exists():
        secret = secret_file.read_text(encoding="utf-8").strip()
        if len(secret) < 32:
            raise RuntimeError("本地 JWT 密钥文件无效，请删除后重新生成")
    else:
        secret = secrets.token_urlsafe(48)
        secret_file.write_text(secret, encoding="utf-8")
        try:
            secret_file.chmod(0o600)
        except OSError:
            pass
    os.environ["JWT_SECRET"] = secret
    return secret
