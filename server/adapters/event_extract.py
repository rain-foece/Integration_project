"""适配器事件抽取辅助：本机时区标签与异常隔离。"""

from datetime import datetime, timezone

from server.adapters.base_adapter import ToolResult


def local_timezone_label() -> str:
    """当前本机时区偏移标签，如 +08:00。"""
    offset = datetime.now(timezone.utc).astimezone().utcoffset()
    total = int(offset.total_seconds())
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    return f"{sign}{total // 3600:02d}:{(total % 3600) // 60:02d}"


def safe_extract(adapter, result: ToolResult, params: dict) -> list[dict]:
    """抽取事件但绝不因抽取失败影响工具结果。"""
    if not getattr(result, "success", False):
        return []
    try:
        return list(adapter.extract_events(result, params))
    except Exception:
        return []
