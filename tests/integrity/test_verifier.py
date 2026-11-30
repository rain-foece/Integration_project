import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from server.integrity.package import export_case_package
from verifier.core import verify_package


async def make_package(client, analyst_headers, db_engine, tmp_path):
    created = await client.post("/api/v1/cases", headers=analyst_headers, json={"case_number": "VERIFY-1", "name": "离线验证"})
    case_id = created.json()["id"]
    assert (await client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)).status_code == 200
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    path = tmp_path / "verify.zip"
    async with factory() as db:
        await export_case_package(db, case_id, path)
    return path


def run_cli(path, public_key=None):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    command = [sys.executable, "-m", "verifier", str(path), "--json"]
    if public_key is not None:
        command.extend(["--public-key", str(public_key)])
    return subprocess.run(
        command,
        cwd=Path(__file__).resolve().parents[2], env=env,
        capture_output=True, text=True, timeout=30,
    )


@pytest.mark.asyncio
async def test_offline_cli_reports_complete(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    result = run_cli(path)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "complete"
    assert report["valid"] is True


@pytest.mark.asyncio
async def test_offline_cli_can_pin_external_public_key(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        public_key = tmp_path / "trusted.pem"
        public_key.write_bytes(archive.read("public_key.pem"))
    trusted = run_cli(path, public_key)
    assert trusted.returncode == 0, trusted.stderr
    report = json.loads(trusted.stdout)
    assert report["trusted_key"] is True
    wrong_key = tmp_path / "wrong.pem"
    wrong_key.write_text("not-a-key", encoding="utf-8")
    rejected = run_cli(path, wrong_key)
    assert rejected.returncode == 1


@pytest.mark.asyncio
async def test_offline_verifier_rejects_audit_tampering_with_seq(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    audit = json.loads(files["audit.json"])
    audit[0]["action"] = "tampered"
    files["audit.json"] = json.dumps(audit).encode()
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    result = run_cli(path)
    assert result.returncode == 1
    assert "seq=1" in result.stdout


@pytest.mark.asyncio
async def test_offline_verifier_safely_rejects_missing_key_and_bad_signature(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist() if name != "public_key.pem"}
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    assert verify_package(path).status == "broken"
    result = run_cli(path)
    assert result.returncode == 1
    assert "缺少" in result.stdout


@pytest.mark.asyncio
async def test_offline_verifier_rejects_traversal_and_malformed_signature(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    files["signature.txt"] = b"not-a-signature"
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    assert not verify_package(path).valid
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../escape", b"x")
    assert not verify_package(path).valid
