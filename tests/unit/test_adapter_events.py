"""阶段三 3-2：第一批适配器事件抽取测试。"""

from datetime import datetime, timezone

from server.adapters.base_adapter import BaseToolAdapter, ToolResult
from server.adapters.event_extract import local_timezone_label, safe_extract
from server.adapters.exiftool_adapter import ExifToolAdapter
from server.adapters.ten_editor_adapter import TenEditorAdapter
from server.adapters.wireshark_adapter import WiresharkAdapter


class _NoEventsAdapter(BaseToolAdapter):
    @property
    def tool_name(self):
        return "noop"

    @property
    def version(self):
        return "1.0"

    def validate_input(self, params):
        return True

    async def run(self, params):
        return ToolResult(success=True)


def test_base_adapter_default_extract_events_is_empty():
    adapter = _NoEventsAdapter()
    assert adapter.extract_events(ToolResult(success=True, data={}), {}) == []
    assert safe_extract(adapter, ToolResult(success=True, data={}), {}) == []


def test_safe_extract_returns_empty_on_failure_or_exception():
    class _Boom(_NoEventsAdapter):
        def extract_events(self, result, params):
            raise RuntimeError("boom")

    assert safe_extract(_Boom(), ToolResult(success=True, data={}), {}) == []
    assert safe_extract(ExifToolAdapter(), ToolResult(success=False, error="x"), {}) == []


def test_exiftool_extract_events():
    adapter = ExifToolAdapter()
    result = ToolResult(
        success=True,
        data={
            "file": "/data/x.jpg",
            "metadata": {
                "DateTimeOriginal": "2026:01:02 03:04:05",
                "CreateDate": "2026:01:02 03:04:05",
                "FileModifyDate": "2026:01:03 00:00:00",
            },
        },
    )
    events = adapter.extract_events(result, {})
    types = {e["event_type"] for e in events}
    assert {"photo_taken", "file_created", "file_modified"} <= types
    by_type = {e["event_type"]: e for e in events}
    assert by_type["photo_taken"]["timestamp"] == "2026:01:02 03:04:05"
    assert by_type["photo_taken"]["source_tool"] == "exiftool"
    assert by_type["photo_taken"]["entity_value"] == "/data/x.jpg"


def test_wireshark_extract_events_keeps_local_timezone_assumption():
    adapter = WiresharkAdapter()
    result = ToolResult(
        success=True,
        data={
            "packets": [
                {
                    "index": 1,
                    "timestamp": "2026-01-02 03:04:05.000000",
                    "src": "1.1.1.1",
                    "dst": "2.2.2.2",
                    "protocol": "TCP",
                }
            ]
        },
    )
    events = adapter.extract_events(result, {})
    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "network_packet"
    assert event["entity_value"] == "1.1.1.1 -> 2.2.2.2"
    assert event["tz_assumed"] is True
    assert event["source_timezone"] == local_timezone_label()


def test_ten_editor_file_stats_event():
    adapter = TenEditorAdapter()
    result = ToolResult(
        success=True,
        data={
            "command": "file_stats",
            "file_path": "/data/bin.bin",
            "modified_timestamp": 1767322800,
        },
    )
    events = adapter.extract_events(result, {})
    assert len(events) == 1
    assert events[0]["event_type"] == "file_modified"
    assert events[0]["timestamp"] == 1767322800
    assert events[0]["tz_assumed"] is False


def test_exiftool_timestamp_normalizes_exif_format():
    from server.services.timeline_service import normalize_timestamp

    dt, assumed = normalize_timestamp("2026:01:02 03:04:05")
    assert dt == datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    assert assumed is True
