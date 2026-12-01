import pytest

from server.adapters.john_adapter import JohnAdapter
from server.adapters.volatility_adapter import VolatilityAdapter
from server.adapters.testdisk_adapter import TestDiskAdapter as DiskAdapter
from server.adapters.windbg_adapter import WinDbgAdapter
from server.adapters.networkminer_adapter import NetworkMinerAdapter
from server.adapters.fiddler_adapter import FiddlerAdapter


@pytest.mark.parametrize("adapter_cls,params", [
    (JohnAdapter, {"command": "crack", "hash_file": "x", "hash_format": "../../etc/passwd"}),
    (JohnAdapter, {"command": "crack", "hash_file": "x", "timeout": -1}),
    (VolatilityAdapter, {"command": "run", "memory_dump": "x", "plugin": "windows.pslist", "extra_args": ["--bad-option"]}),
    (DiskAdapter, {"command": "recover", "image_file": "x", "output_dir": "/tmp/out", "file_types": "all;calc"}),
    (WinDbgAdapter, {"command": "analyze", "dump_file": "x", "commands": "!analyze;.shell calc"}),
    (NetworkMinerAdapter, {"command": "extract", "pcap_file": "x", "output_dir": "/tmp/out", "extra_args": ["--bad"]}),
    (FiddlerAdapter, {"command": "export", "saz_file": "x", "output_dir": "/tmp/out", "extra_args": ["--bad"]}),
])
def test_external_adapters_reject_unapproved_parameters(adapter_cls, params):
    assert adapter_cls().validate_input(params) is False


def test_volatility_rejects_arbitrary_extra_arguments():
    params = {"command": "run", "memory_dump": "dump.raw", "plugin": "windows.pslist", "extra_args": ["--output", "json"]}
    assert VolatilityAdapter().validate_input(params) is False


def test_testdisk_rejects_empty_disk_identifier():
    assert DiskAdapter().validate_input({"command": "analyze", "disk": ""}) is False


def test_fiddler_rejects_script_metacharacters_in_archive_path(tmp_path, monkeypatch):
    from server.config import settings

    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path))
    archive = tmp_path / 'bad";raise Exception("injected");#.saz'
    assert FiddlerAdapter().validate_input({"command": "export", "saz_file": str(archive)}) is False


def test_external_tool_inputs_use_executable_adjacent_tools_directory(tmp_path, monkeypatch):
    from server.adapters import param_schema

    tools_dir = tmp_path / "tools"
    tools_dir.mkdir()
    archive = tools_dir / "capture.saz"
    archive.write_bytes(b"test")
    monkeypatch.setattr(param_schema, "get_tools_dir", lambda: tools_dir, raising=False)
    assert param_schema.path_in_allowed_roots(str(archive)) is True
