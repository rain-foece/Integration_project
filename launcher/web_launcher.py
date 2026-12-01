# 取证平台 - 浏览器模式启动器。

import sys
import time
import webbrowser
import threading
import asyncio
from pathlib import Path

# 打包资源位于解包目录，可变数据位于用户数据目录
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server.runtime_paths import get_bundle_dir, get_data_dir

_BUNDLE_DIR = get_bundle_dir()
_DATA_DIR = get_data_dir()
sys.path.insert(0, str(_BUNDLE_DIR))
_DATA_DIR.mkdir(parents=True, exist_ok=True)


def main():
    import socket
    from launcher.bootstrap import ensure_local_secret

    ensure_local_secret(_DATA_DIR)
    port = 8000
    no_browser = False
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--port" and i + 1 < len(args):
            port = int(args[i + 1])
            i += 2
        elif args[i] == "--no-browser":
            no_browser = True
            i += 1
        else:
            i += 1

    for p in range(port, port + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                port = p
                break
            except OSError:
                continue

    url = f"http://127.0.0.1:{port}"

    print("=" * 60)
    print(f"  电子数据取证工具集成系统 v3.0")
    print(f"  服务地址: {url}")
    print("=" * 60)

    def _serve():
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
            loop.run_until_complete(server.serve())
        finally:
            loop.close()

    server_thread = threading.Thread(target=_serve, daemon=True)
    server_thread.start()

    import urllib.request
    for _ in range(30):
        try:
            urllib.request.urlopen(f"{url}/health", timeout=1)
            break
        except Exception:
            time.sleep(0.5)

    print("  服务已就绪")

    if not no_browser:
        def _open():
            time.sleep(0.5)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()
        print(f"  浏览器已打开: {url}")

    print("  按 Ctrl+C 停止服务")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("  服务已停止")


if __name__ == "__main__":
    main()