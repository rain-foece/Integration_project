"""阶段三 3-3：第二批适配器事件抽取测试。"""

from server.adapters.event_extract import scan_events
from server.adapters.fiddler_adapter import FiddlerAdapter
from server.adapters.ibackupbot_adapter import IBackupBotAdapter
from server.adapters.networkminer_adapter import NetworkMinerAdapter
from server.adapters.testdisk_adapter import TestDiskAdapter
from server.adapters.volatility_adapter import VolatilityAdapter
from server.adapters.base_adapter import ToolResult


def test_ibackupbot_message_events():
    adapter = IBackupBotAdapter()
    result = ToolResult(
        success=True,
        data={
            "messages": [
                {
                    "address": "+8613800000000",
                    "date": "2026-01-02T03:04:05+00:00",
                    "text": "hello",
                    "direction": "out",
                    "service": "SMS",
                },
                {
                    "address": "+8613800000001",
                    "date": "2026-01-02T04:04:05+00:00",
                    "text": "world",
                    "direction": "in",
                    "service": "SMS",
                },
            ]
        },
    )
    events = adapter.extract_events(result, {})
    assert len(events) == 2
    types = {e["event_type"] for e in events}
    assert types == {"message_sent", "message_received"}
    assert events[0]["entity_value"] == "+8613800000000"
    assert events[0]["source_tool"] == "ibackupbot"


def test_generic_scan_maps_timestamp_keys():
    data = {
        "processes": [{"pid": 1, "created": "2026-01-02T03:04:05+00:00", "name": "x"}],
        "files": [{"name": "a", "mtime": "2026-01-02T03:04:06+00:00"}],
        "sessions": [{"time": "2026-01-02T03:04:07+00:00", "url": "u"}],
        "found": [{"path": "/x", "ctime": "2026-01-02T03:04:08+00:00"}],
    }
    events = scan_events("volatility", data)
    types = {e["event_type"] for e in events}
    assert types == {"object_created", "object_modified", "tool_timestamp"}
    assert len(events) == 4
    assert all(e["source_tool"] == "volatility" for e in events)


def test_second_batch_adapters_use_generic_scan():
    volatility = VolatilityAdapter()
    events = volatility.extract_events(
        ToolResult(success=True, data={"processes": [{"created": "2026-01-02T03:04:05+00:00"}]}),
        {},
    )
    assert [e["event_type"] for e in events] == ["object_created"]

    miner = NetworkMinerAdapter()
    events = miner.extract_events(
        ToolResult(success=True, data={"files": [{"mtime": "2026-01-02T03:04:05+00:00"}]}),
        {},
    )
    assert [e["event_type"] for e in events] == ["object_modified"]

    fiddler = FiddlerAdapter()
    events = fiddler.extract_events(
        ToolResult(success=True, data={"sessions": [{"time": "2026-01-02T03:04:05+00:00"}]}),
        {},
    )
    assert [e["event_type"] for e in events] == ["tool_timestamp"]

    testdisk = TestDiskAdapter()
    events = testdisk.extract_events(
        ToolResult(success=True, data={"found": [{"ctime": "2026-01-02T03:04:05+00:00"}]}),
        {},
    )
    assert [e["event_type"] for e in events] == ["object_created"]


def test_event_capable_sources_reach_eight():
    from server.adapters.exiftool_adapter import ExifToolAdapter
    from server.adapters.ten_editor_adapter import TenEditorAdapter
    from server.adapters.wireshark_adapter import WiresharkAdapter

    adapters = [
        ExifToolAdapter(), WiresharkAdapter(), TenEditorAdapter(), IBackupBotAdapter(),
        VolatilityAdapter(), NetworkMinerAdapter(), FiddlerAdapter(), TestDiskAdapter(),
    ]
    capable = [a for a in adapters if a.extract_events(ToolResult(success=True, data={}), {}) == []]
    assert len(capable) == 8


def test_scan_ignores_non_success_and_deep_nesting_beyond_limit():
    assert scan_events("x", None) == []
    deep = {"a": {"b": {"c": {"d": {"e": [{"created": "2026-01-02T03:04:05+00:00"}]}}}}}
    assert scan_events("x", deep) == []
