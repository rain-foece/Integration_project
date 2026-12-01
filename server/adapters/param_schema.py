import re
from pathlib import Path

from server.config import settings
from server.tools_config import get_tools_dir
from server.utils.path_security import resolve_within


def validate_param_keys(params: dict, allowed: set[str]) -> bool:
    return set(params).issubset(allowed | {"timeout"})


def valid_timeout(params: dict) -> bool:
    timeout = params.get("timeout", 600)
    return isinstance(timeout, (int, float)) and not isinstance(timeout, bool) and 1 <= timeout <= 3600


def path_in_allowed_roots(value: str, *, directory: bool = False) -> bool:
    try:
        path = Path(value)
        resolved = path.resolve(strict=False)
        roots = [Path(settings.STORAGE_ROOT).resolve(), get_tools_dir().resolve()]
        if not any(resolved.is_relative_to(root.resolve()) for root in roots):
            return False
        if directory:
            return not resolved.exists() or resolved.is_dir()
        return not resolved.exists() or resolved.is_file()
    except (OSError, RuntimeError, ValueError):
        return False


def safe_token(value: str) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_.:/\\-]{1,255}", value))


def safe_script_path(value: str) -> bool:
    return (
        isinstance(value, str)
        and not any(character in value for character in ('"', "\r", "\n", "\x00"))
        and path_in_allowed_roots(value)
    )
