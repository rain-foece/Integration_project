import sys
from pathlib import Path
from types import SimpleNamespace

from launcher import desktop_app
from webview.event import Event, EventContainer


def test_desktop_configures_persistent_runtime_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("RUN_MODE", "web")
    desktop_app.configure_runtime_environment(tmp_path)
    import os
    assert os.environ["RUN_MODE"] == "desktop"
    assert os.environ["DB_PATH"] == str(tmp_path / "forensics.db")
    assert os.environ["STORAGE_ROOT"] == str(tmp_path / "storage")
    assert tmp_path.is_dir()


def test_desktop_creates_native_window_with_bundled_icon(monkeypatch):
    captured = {}
    events = EventContainer()
    events.closing = Event(None, should_lock=True)
    window = SimpleNamespace(events=events)

    def create_window(**kwargs):
        captured.update(kwargs)
        return window

    fake_webview = SimpleNamespace(create_window=create_window, start=lambda **kwargs: None)
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    result = desktop_app._create_window("http://127.0.0.1:8000")
    assert result is window
    assert captured["url"] == "http://127.0.0.1:8000"
    assert "icon" not in captured
    assert captured["min_size"] == (960, 600)
    assert len(window.events.closing) == 1


def test_desktop_passes_icon_to_webview_start(monkeypatch):
    captured = {}

    def start(**kwargs):
        captured.update(kwargs)

    events = EventContainer()
    events.closing = Event(None, should_lock=True)
    window = SimpleNamespace(events=events)
    fake_webview = SimpleNamespace(create_window=lambda **kwargs: window, start=start)
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    desktop_app._run_window("http://127.0.0.1:8000")
    assert captured["debug"] is False
    assert captured["icon"] == str(desktop_app.get_bundle_dir() / "web" / "favicon.ico")


def test_desktop_startup_errors_use_message_box(monkeypatch):
    messages = []
    monkeypatch.setattr(
        desktop_app.ctypes.windll.user32,
        "MessageBoxW",
        lambda hwnd, text, caption, flags: messages.append((text, caption, flags)) or 0,
    )
    desktop_app._show_error("启动失败")
    assert messages
    assert "启动失败" in messages[0][0]
    assert desktop_app.APP_TITLE in messages[0][1]


def test_desktop_single_instance_lock_rejects_second_owner(tmp_path):
    import pytest

    if sys.platform != "win32":
        pytest.skip("Windows desktop single-instance lock")
    first = desktop_app.acquire_single_instance_lock(tmp_path)
    try:
        with pytest.raises(RuntimeError, match="已经运行"):
            desktop_app.acquire_single_instance_lock(tmp_path)
    finally:
        desktop_app.release_single_instance_lock(first)


def test_desktop_shutdown_signals_and_joins_server(monkeypatch):
    calls = []
    server = SimpleNamespace(should_exit=False)

    class Thread:
        def is_alive(self):
            return True

        def join(self, timeout):
            calls.append(("join", timeout))

    desktop_app._stop_server({"server": server}, Thread())
    assert server.should_exit is True
    assert calls == [("join", 10)]
