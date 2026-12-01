import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from server import runtime_paths


def test_source_mode_uses_repository_root(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    root = Path(__file__).resolve().parents[2]
    assert runtime_paths.get_bundle_dir() == root
    assert runtime_paths.get_app_dir() == root
    assert runtime_paths.get_data_dir() == root


def test_frozen_mode_separates_bundle_app_and_persistent_data(monkeypatch, tmp_path):
    executable = tmp_path / "Program Files" / "Forensics" / "ForensicsPlatform.exe"
    bundle = tmp_path / "unpacked"
    local_app_data = tmp_path / "Local AppData"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))

    assert runtime_paths.get_bundle_dir() == bundle
    assert runtime_paths.get_app_dir() == executable.parent
    assert runtime_paths.get_data_dir() == local_app_data / "ForensicsPlatform"


def test_frozen_tools_directory_is_next_to_executable(monkeypatch, tmp_path):
    from server import tools_config

    executable = tmp_path / "ForensicsPlatform.exe"
    with monkeypatch.context() as patch:
        patch.setattr(sys, "frozen", True, raising=False)
        patch.setattr(sys, "executable", str(executable))
        patch.delenv("FORENSICS_TOOLS_DIR", raising=False)
        importlib.reload(tools_config)
        assert tools_config.get_tools_dir() == tmp_path / "tools"
    importlib.reload(tools_config)


def test_frozen_desktop_ignores_dotenv_and_forces_persistent_sqlite(tmp_path):
    root = Path(__file__).resolve().parents[2]
    local_app_data = tmp_path / "Local AppData"
    expected_db = local_app_data / "ForensicsPlatform" / "forensics.db"
    (tmp_path / ".env").write_text("DB_PATH=malicious.db\nDATABASE_URL=sqlite+aiosqlite:///malicious.db\n", encoding="utf-8")
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(root),
        "LOCALAPPDATA": str(local_app_data),
        "RUN_MODE": "desktop",
        "JWT_SECRET": "test-only-secret-key-with-at-least-32-bytes",
        "DB_PATH": str(expected_db),
        "STORAGE_ROOT": str(local_app_data / "ForensicsPlatform" / "storage"),
        "DATABASE_URL": "sqlite+aiosqlite:///malicious.db",
    })
    code = """
import json, sys
sys.frozen = True
sys._MEIPASS = %r
from server.config import Settings, settings
print(json.dumps({"env_file": Settings.model_config.get("env_file"), "database_url": settings.DATABASE_URL}))
""" % str(tmp_path / "bundle")
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    data = json.loads(result.stdout.strip().splitlines()[-1])
    assert data["env_file"] is None
    assert data["database_url"] == f"sqlite+aiosqlite:///{expected_db}"


def test_application_version_is_consistent():
    from server.config import Settings

    settings = Settings(_env_file=None, RUN_MODE="web", JWT_SECRET="test-only-secret-key-with-at-least-32-bytes")
    assert settings.APP_VERSION == "3.0.0"
