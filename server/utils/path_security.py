import re
from pathlib import Path


class PathSecurityError(ValueError):
    pass


def resolve_within(path: str | Path, root: str | Path, *, must_exist: bool = True) -> Path:
    candidate = Path(path)
    resolved_root = Path(root).resolve()
    try:
        resolved = candidate.resolve(strict=must_exist)
    except (OSError, RuntimeError) as exc:
        raise PathSecurityError("路径不存在或包含无法解析的符号链接") from exc
    if not resolved.is_relative_to(resolved_root):
        raise PathSecurityError("路径超出允许的存储目录")
    return resolved


def sanitize_filename(filename: str) -> str:
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", name).strip(" .")
    return name[:200] or "evidence.bin"
