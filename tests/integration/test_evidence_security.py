import hashlib

import pytest

from server.config import settings


async def create_case(client, headers):
    response = await client.post("/api/v1/cases", headers=headers, json={"case_number": "CASE-PATH", "name": "路径测试"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_register_rejects_file_outside_ingest_sandbox(client, tmp_path, analyst_headers):
    case_id = await create_case(client, analyst_headers)
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    response = await client.post(
        "/api/v1/evidences", headers=analyst_headers,
        json={"case_id": case_id, "name": "secret", "file_path": str(outside)},
    )
    assert response.status_code == 403


async def test_register_accepts_file_inside_ingest_sandbox(client, analyst_headers):
    case_id = await create_case(client, analyst_headers)
    incoming = __import__("pathlib").Path(settings.STORAGE_ROOT) / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    evidence = incoming / "sample.raw"
    evidence.write_bytes(b"forensic sample")
    response = await client.post(
        "/api/v1/evidences", headers=analyst_headers,
        json={"case_id": case_id, "name": "sample.raw", "file_path": str(evidence)},
    )
    assert response.status_code == 201, response.text
    assert response.json()["sha256_hash"] == hashlib.sha256(b"forensic sample").hexdigest()


async def test_register_rejects_parent_traversal(client, tmp_path, analyst_headers):
    case_id = await create_case(client, analyst_headers)
    incoming = __import__("pathlib").Path(settings.STORAGE_ROOT) / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    response = await client.post(
        "/api/v1/evidences", headers=analyst_headers,
        json={"case_id": case_id, "name": "bad", "file_path": str(incoming / ".." / "secret.txt")},
    )
    assert response.status_code == 403


async def test_upload_sanitizes_windows_traversal_filename(client, analyst_headers):
    case_id = await create_case(client, analyst_headers)
    response = await client.post(
        f"/api/v1/evidences/upload?case_id={case_id}", headers=analyst_headers,
        files={"file": ("..\\..\\escape.txt", b"payload", "text/plain")},
    )
    assert response.status_code == 201, response.text
    stored = __import__("pathlib").Path(response.json()["file_path"])
    assert stored.resolve().is_relative_to((__import__("pathlib").Path(settings.STORAGE_ROOT) / "evidences").resolve())
    assert stored.read_bytes() == b"payload"


async def test_upload_rejects_oversize_and_removes_partial_file(client, analyst_headers, monkeypatch):
    case_id = await create_case(client, analyst_headers)
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE", 4)
    response = await client.post(
        f"/api/v1/evidences/upload?case_id={case_id}", headers=analyst_headers,
        files={"file": ("large.txt", b"12345678", "text/plain")},
    )
    assert response.status_code == 413
    assert not list((__import__("pathlib").Path(settings.STORAGE_ROOT) / "evidences").rglob("*.txt"))
