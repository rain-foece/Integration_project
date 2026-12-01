import pkgutil
import runpy
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[2]


def _collect_submodules(package):
    imported = __import__(package, fromlist=["__path__"])
    return [
        f"{package}.{module.name}"
        for module in pkgutil.walk_packages(imported.__path__, prefix=f"{package}.")
    ]


def _load_spec():
    calls = {}

    def analysis(*args, **kwargs):
        calls["analysis"] = {"args": args, "kwargs": kwargs}
        return SimpleNamespace(pure=object(), scripts=[], binaries=[], datas=[])

    def exe(*args, **kwargs):
        calls["exe"] = {"args": args, "kwargs": kwargs}
        return object()

    def collect(*args, **kwargs):
        calls["collect"] = True
        return object()

    namespace = {
        "SPECPATH": str(ROOT / "system"),
        "Analysis": analysis,
        "PYZ": lambda *args, **kwargs: object(),
        "EXE": exe,
        "COLLECT": collect,
        "collect_submodules": _collect_submodules,
    }
    runpy.run_path(str(ROOT / "system" / "ForensicsPlatform.spec"), init_globals=namespace)
    return calls


def test_spec_builds_one_windowless_executable_with_bundled_frontend():
    calls = _load_spec()
    analysis = calls["analysis"]
    exe = calls["exe"]

    assert not calls.get("collect", False)
    assert exe["kwargs"]["console"] is False
    assert exe["kwargs"]["name"] == "ForensicsPlatform"
    assert len(exe["args"]) == 5
    assert (str(ROOT / "web"), "web") in analysis["kwargs"]["datas"]
    assert str(ROOT / "launcher" / "desktop_app.py") in analysis["args"][0]


def test_spec_uses_application_assets_and_covers_server_and_verifier_modules():
    calls = _load_spec()
    kwargs = calls["exe"]["kwargs"]
    hidden = set(calls["analysis"]["kwargs"]["hiddenimports"])

    assert kwargs["icon"] == str(ROOT / "system" / "app.ico")
    assert kwargs["version"] == str(ROOT / "system" / "version_info.txt")
    assert {"server", "server.main", "server.integrity.seal", "verifier.core"} <= hidden
    assert "passlib.handlers.bcrypt" in hidden
    assert "webview.platforms.winforms" in hidden
    assert "webview.platforms.edgechromium" in hidden


def test_window_icon_is_a_valid_multisize_ico():
    icon_path = ROOT / "web" / "favicon.ico"
    data = icon_path.read_bytes()
    reserved = data[:2]
    image_type = int.from_bytes(data[2:4], "little")
    image_count = int.from_bytes(data[4:6], "little")

    assert reserved == b"\x00\x00"
    assert image_type == 1
    assert image_count >= 3
    for index in range(image_count):
        offset = 6 + index * 16
        width, height = data[offset], data[offset + 1]
        assert width == 0 or width >= 16
        assert height == 0 or height >= 16
