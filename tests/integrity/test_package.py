import json
import zipfile

import pytest

from server.integrity.package import export_case_package, verify_case_package
from server.models import get_db


async def make_package(client, analyst_headers, db_engine, tmp_path):
    from sqlalchemy.ext.asyncio import async_sessionmaker
    created = await client.post("/api/v1/cases", headers=analyst_headers, json={"case_number": "PKG-1", "name": "证据包"})
    case_id = created.json()["id"]
    storage = tmp_path / "storage" / "incoming"
    storage.mkdir(parents=True, exist_ok=True)
    evidence = storage / "sample.raw"
    evidence.write_bytes(b"evidence-content")
    uploaded = await client.post(f"/api/v1/evidences/upload?case_id={case_id}", headers=analyst_headers, files={"file": ("sample.raw", b"evidence-content", "application/octet-stream")})
    assert uploaded.status_code == 201, uploaded.text
    sealed = await client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)
    assert sealed.status_code == 200, sealed.text
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    path = tmp_path / "case.zip"
    async with factory() as db:
        await export_case_package(db, case_id, path)
    return path


def canonical_json_for_test(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def rewrite(path, member, transform):
    with zipfile.ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    files[member] = transform(files[member])
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)


@pytest.mark.asyncio
async def test_package_contains_self_contained_evidence_and_verifies(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        assert {"manifest.json", "public_key.pem", "audit.json", "merkle.json", "seal.json", "signature.txt"} <= names
        assert any(name.startswith("evidence/") for name in names)
        assert json.loads(archive.read("seal.json"))["timestamp_status"] == "local"
    report = verify_case_package(path)
    assert report.valid, report.errors
    assert report.status == "complete"
    assert report.evidence_checked == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("member", ["manifest.json", "audit.json", "signature.txt", "seal.json"])
async def test_package_rejects_metadata_tampering(client, analyst_headers, db_engine, tmp_path, member):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    def tamper(data):
        if member == "manifest.json":
            value = json.loads(data)
            value["case_name"] = "tampered"
            return canonical_json_for_test(value)
        return data + b" "

    rewrite(path, member, tamper)
    report = verify_case_package(path)
    assert not report.valid
    assert report.errors


@pytest.mark.asyncio
async def test_package_download_endpoint(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        case_id = json.loads(archive.read("manifest.json"))["case_id"]
    response = await client.get(f"/api/v1/cases/{case_id}/package", headers=analyst_headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    downloaded = tmp_path / "download.zip"
    downloaded.write_bytes(response.content)
    assert verify_case_package(downloaded).valid


@pytest.mark.asyncio
async def test_package_rejects_evidence_tampering(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        member = next(name for name in archive.namelist() if name.startswith("evidence/"))
    rewrite(path, member, lambda data: b"tampered")
    assert not verify_case_package(path).valid


@pytest.mark.asyncio
async def test_package_rejects_missing_key_and_traversal(client, analyst_headers, db_engine, tmp_path):
    path = await make_package(client, analyst_headers, db_engine, tmp_path)
    with zipfile.ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist() if name != "public_key.pem"}
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    assert not verify_case_package(path).valid
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../escape", b"x")
    assert not verify_case_package(path).valid
