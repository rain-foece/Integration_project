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


TIMESTAMP_EVENT_TYPES = {
    "created": "object_created",
    "ctime": "object_created",
    "modified": "object_modified",
    "mtime": "object_modified",
    "date": "record_date",
    "time": "tool_timestamp",
    "timestamp": "tool_timestamp",
}

_ENTITY_KEYS = ("path", "name", "url", "address", "file", "file_path")


def scan_events(tool_name: str, data, max_depth: int = 4) -> list[dict]:
    """在解析结果中扫描带时间戳字段的记录，归一化为事件字典。"""
    events: list[dict] = []

    def walk(node, depth: int) -> None:
        if depth > max_depth:
            return
        if isinstance(node, dict):
            for key, event_type in TIMESTAMP_EVENT_TYPES.items():
                if key in node and node[key]:
                    record = node
                    entity = ""
                    for ekey in _ENTITY_KEYS:
                        if record.get(ekey):
                            entity = str(record[ekey])
                            break
                    events.append({
                        "source_tool": tool_name,
                        "event_type": event_type,
                        "timestamp": record[key],
                        "entity_type": "object",
                        "entity_value": entity,
                        "description": key,
                        "raw_ref": str(record),
                    })
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for item in node:
                walk(item, depth + 1)

    walk(data, 1)
    return events
