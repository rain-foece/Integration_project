import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path


def run_upgrade(database: Path):
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{database}"
    env["JWT_SECRET"] = "test-only-secret-key-with-at-least-32-bytes"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[2], env=env,
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_empty_database_migration_creates_tables_and_triggers(tmp_path):
    database = tmp_path / "empty.db"
    run_upgrade(database)
    with closing(sqlite3.connect(database)) as conn, conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"cases", "evidences", "tasks", "reports", "audit_logs", "users", "case_seals", "setup_state", "alembic_version"} <= tables
        triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        assert {"audit_logs_no_update", "audit_logs_no_delete"} <= triggers
        columns = {r[1] for r in conn.execute("PRAGMA table_info(audit_logs)")}
        assert {"seq", "prev_hash", "record_hash", "integrity_status"} <= columns


def test_legacy_database_preserves_and_backfills_audit_rows(tmp_path):
    database = tmp_path / "legacy.db"
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("CREATE TABLE audit_logs (id INTEGER PRIMARY KEY, case_id INTEGER, action VARCHAR(256) NOT NULL, detail JSON, operator VARCHAR(128), ip_address VARCHAR(45), created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        conn.execute("INSERT INTO audit_logs (case_id, action, detail, operator) VALUES (1, 'legacy', '{\"b\":2,\"a\":1}', 'analyst')")
        conn.execute("INSERT INTO audit_logs (case_id, action, detail, operator) VALUES (1, 'legacy2', '{}', 'admin')")
    run_upgrade(database)
    with closing(sqlite3.connect(database)) as conn, conn:
        rows = conn.execute("SELECT seq, action, prev_hash, record_hash FROM audit_logs ORDER BY seq").fetchall()
        assert [r[0] for r in rows] == [1, 2]
        assert rows[0][2] == "0" * 64
        assert rows[1][2] == rows[0][3]
        assert all(len(r[3]) == 64 for r in rows)
