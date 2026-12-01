# 取证平台桌面应用 - 原生窗口 + 内置后端。

import sys
import os
import asyncio
import ctypes
import time
import threading
import socket
import secrets
import traceback
from pathlib import Path
from urllib.parse import quote

# 打包资源位于解包目录，可变数据与外部工具分别位于用户数据目录和 EXE 旁
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server.runtime_paths import get_app_dir, get_bundle_dir, get_data_dir

_BUNDLE_DIR = get_bundle_dir()
_APP_DIR = get_app_dir()
_DATA_DIR = get_data_dir()
sys.path.insert(0, str(_BUNDLE_DIR))

APP_TITLE = "电子数据取证工具集成系统"
APP_VERSION = "v3.0.0"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800
WINDOW_MIN_WIDTH = 960
WINDOW_MIN_HEIGHT = 600
ERROR_LOG = _DATA_DIR / "error.log"


def _log(msg: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def configure_runtime_environment(data_dir: Path) -> str:
    data_dir.mkdir(parents=True, exist_ok=True)
    setup_token = secrets.token_urlsafe(32)
    os.environ["RUN_MODE"] = "desktop"
    os.environ["DB_PATH"] = str(data_dir / "forensics.db")
    os.environ["STORAGE_ROOT"] = str(data_dir / "storage")
    os.environ["DESKTOP_SETUP_TOKEN"] = setup_token
    return setup_token


def _configure_logging() -> None:
    if sys.stdout is None:
        sys.stdout = open(ERROR_LOG, "a", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = sys.stdout


def acquire_single_instance_lock(data_dir: Path):
    import msvcrt

    data_dir.mkdir(parents=True, exist_ok=True)
    handle = open(data_dir / ".instance.lock", "a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as exc:
        handle.close()
        raise RuntimeError("程序已经运行，请使用已有的桌面窗口") from exc
    return handle


def release_single_instance_lock(handle) -> None:
    if handle is None:
        return
    import msvcrt

    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        handle.close()


def _show_error(message: str) -> None:
    _log(message)
    try:
        ctypes.windll.user32.MessageBoxW(None, message, APP_TITLE, 0x10)
    except Exception:
        pass


def _create_window(url: str):
    import webview
    window = webview.create_window(
        title=f"{APP_TITLE} {APP_VERSION}",
        url=url,
        width=WINDOW_WIDTH,
        height=WINDOW_HEIGHT,
        min_size=(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT),
        resizable=True,
        fullscreen=False,
        confirm_close=False,
        text_select=True,
    )
    _log("  桌面窗口已创建")

    def on_closing():
        _log("  窗口关闭")

    window.events.closing += on_closing
    return window


def _run_window(url: str) -> None:
    import webview
    window = _create_window(url)
    webview.start(debug=False, icon=str(get_bundle_dir() / "web" / "favicon.ico"))


def _find_free_port(start: int = 8000, max_attempts: int = 20) -> int:
    for port in range(start, start + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start


def _wait_for_server(url: str, timeout: float = 20.0) -> bool:
    import urllib.request
    start = time.time()
    while time.time() - start < timeout:
        try:
            req = urllib.request.Request(url)
            urllib.request.urlopen(req, timeout=1)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def _start_server(port: int, state: dict):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        import uvicorn
        config = uvicorn.Config(
            "server.main:app",
            host="127.0.0.1",
            port=port,
            log_level="warning",
            loop="asyncio",
        )
        server = uvicorn.Server(config)
        state["server"] = server
        loop.run_until_complete(server.serve())
    except Exception as e:
        state["error"] = str(e)
        _log(f"服务器异常: {e}\n{traceback.format_exc()}")
    finally:
        try:
            from server.models import close_db
            loop.run_until_complete(close_db())
        except Exception as e:
            _log(f"数据库关闭异常: {e}")
        loop.close()


def _stop_server(state: dict, server_thread) -> None:
    server = state.get("server")
    if server is not None:
        server.should_exit = True
    if server_thread.is_alive():
        server_thread.join(timeout=10)


def main():
    from launcher.bootstrap import ensure_local_secret

    setup_token = configure_runtime_environment(_DATA_DIR)
    _configure_logging()
    instance_lock = acquire_single_instance_lock(_DATA_DIR)
    state = {}
    server_thread = None
    try:
        ensure_local_secret(_DATA_DIR)
        port = _find_free_port(8000)
        args = sys.argv[1:]
        i = 0
        while i < len(args):
            if args[i] == "--port" and i + 1 < len(args):
                port = int(args[i + 1])
                i += 2
            else:
                i += 1

        url = f"http://127.0.0.1:{port}"
        page_url = f"{url}/login.html?setup_token={quote(setup_token)}"

        _log("=" * 60)
        _log(f"  {APP_TITLE} {APP_VERSION}")
        _log("=" * 60)
        _log(f"  服务地址: {url}")

        tools_dir = _APP_DIR / "tools"
        _log(f"  工具目录: {tools_dir}")
        if not tools_dir.exists():
            _log("  [提示] 外部工具目录不存在，6 个外部工具将不可用")
        _log("=" * 60)

        _log("  正在启动服务...")
        server_thread = threading.Thread(target=_start_server, args=(port, state), daemon=True)
        server_thread.start()

        if not _wait_for_server(f"{url}/health", timeout=20.0):
            detail = state.get("error", "无额外错误信息")
            raise RuntimeError(f"服务器启动超时，请查看 error.log；{detail}")

        _log("  服务已就绪，正在打开桌面窗口...")
        _run_window(page_url)
    finally:
        if server_thread is not None:
            _stop_server(state, server_thread)
        release_single_instance_lock(instance_lock)
        _log("  服务已停止")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        _show_error(f"程序启动失败：{exc}\n\n详细信息已写入：{ERROR_LOG}")
        sys.exit(1)