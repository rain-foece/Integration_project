import os
import uuid
from contextlib import contextmanager
from pathlib import Path

from server.config import settings
from server.integrity.crypto import generate_sm2_keypair, public_key_for_private


@contextmanager
def _key_lock(path: Path):
    with path.open("a+b") as lock:
        lock.write(b"\0")
        lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _write_atomic(path: Path, value: str) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(value, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def get_signing_keys() -> tuple[str, str]:
    root = Path(settings.STORAGE_ROOT) / "integrity"
    root.mkdir(parents=True, exist_ok=True)
    private_path = root / "sm2_private.pem"
    public_path = root / "sm2_public.pem"
    with _key_lock(root / ".keys.lock"):
        if private_path.exists() and public_path.exists():
            private_key = private_path.read_text(encoding="utf-8")
            public_key = public_path.read_text(encoding="utf-8")
        else:
            private_key = private_path.read_text(encoding="utf-8") if private_path.exists() else ""
            public_key = public_path.read_text(encoding="utf-8") if public_path.exists() else ""
            if not private_key:
                private_key, public_key = generate_sm2_keypair()
            elif not public_key:
                public_key = public_key_for_private(private_key)
            _write_atomic(private_path, private_key)
            _write_atomic(public_path, public_key)
        if public_key_for_private(private_key) != public_key:
            raise ValueError("SM2 签名密钥对不匹配")
        return private_key, public_key
