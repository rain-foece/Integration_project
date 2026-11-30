import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from server.config import settings
from server.integrity.crypto import sm2_verify
from server.integrity.keys import get_signing_keys
from server.integrity.package import export_case_package
from server.integrity.seal import CaseSealedError, EvidenceIntegrityError
from server.models.evidence import Evidence
from server.models.report import Report
from server.services.report_service import generate_report_html
from server.services.task_service import update_task_status
from server.models.task import TaskStatus


async def create_sealed_case_with_evidence(client, analyst_headers, db_engine, tmp_path):
    created = await client.post(
        "/api/v1/cases", headers=analyst_headers,
        json={"case_number": "REVIEW-1", "name": "回归案件"},
    )
    case_id = created.json()["id"]
    incoming = tmp_path / "storage" / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    (incoming / "sample.raw").write_bytes(b"registered-evidence")
    uploaded = await client.post(
        f"/api/v1/evidences/upload?case_id={case_id}", headers=analyst_headers,
        files={"file": ("sample.raw", b"registered-evidence", "application/octet-stream")},
    )
    assert uploaded.status_code == 201
    sealed = await client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)
    assert sealed.status_code == 200, sealed.text
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    return case_id, factory


@pytest.mark.asyncio
async def test_export_rejects_post_seal_evidence_file_modification(
    client, analyst_headers, db_engine, tmp_path,
):
    case_id, factory = await create_sealed_case_with_evidence(
        client, analyst_headers, db_engine, tmp_path,
    )
    async with factory() as db:
        evidence = (await db.execute(select(Evidence).where(Evidence.case_id == case_id))).scalar_one()
        Path(evidence.file_path).write_bytes(b"modified-after-seal")
    async with factory() as db:
        with pytest.raises(EvidenceIntegrityError, match="不一致"):
            await export_case_package(db, case_id, tmp_path / "tampered.zip")


@pytest.mark.asyncio
async def test_seal_rejects_modified_evidence(client, analyst_headers, db_engine, tmp_path):
    created = await client.post(
        "/api/v1/cases", headers=analyst_headers,
        json={"case_number": "REVIEW-2", "name": "封存前篡改"},
    )
    case_id = created.json()["id"]
    incoming = tmp_path / "storage" / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    (incoming / "sample.raw").write_bytes(b"registered-evidence")
    uploaded = await client.post(
        f"/api/v1/evidences/upload?case_id={case_id}", headers=analyst_headers,
        files={"file": ("sample.raw", b"registered-evidence", "application/octet-stream")},
    )
    assert uploaded.status_code == 201
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        evidence = (await db.execute(select(Evidence).where(Evidence.case_id == case_id))).scalar_one()
        Path(evidence.file_path).write_bytes(b"modified-before-seal")
    response = await client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_sealed_report_generation_does_not_mutate_report_record(
    client, analyst_headers, db_engine, tmp_path,
):
    created = await client.post(
        "/api/v1/cases", headers=analyst_headers,
        json={"case_number": "REVIEW-3", "name": "只读报告"},
    )
    case_id = created.json()["id"]
    report = await client.post(
        "/api/v1/reports", headers=analyst_headers,
        json={"case_id": case_id, "title": "分析报告", "content": {"result": {"value": 1}}},
    )
    report_id = report.json()["id"]
    assert (await client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)).status_code == 200
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        generated = await generate_report_html(db, report_id)
        assert generated.html_path
        await db.commit()
    async with factory() as db:
        stored = (await db.execute(select(Report).where(Report.id == report_id))).scalar_one()
        assert stored.html_path is None
        assert "integrity_document" not in stored.content
        assert "证据完整性与封存验证报告" in Path(generated.html_path).read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_sealed_task_status_update_is_rejected(client, analyst_headers, db_engine):
    created = await client.post(
        "/api/v1/cases", headers=analyst_headers,
        json={"case_number": "REVIEW-4", "name": "只读任务"},
    )
    case_id = created.json()["id"]
    task = await client.post(
        "/api/v1/tasks", headers=analyst_headers,
        json={"case_id": case_id, "tool_name": "missing-tool"},
    )
    task_id = task.json()["id"]
    assert (await client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)).status_code == 200
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as db:
        with pytest.raises(CaseSealedError):
            await update_task_status(db, task_id, TaskStatus.COMPLETED)


@pytest.mark.asyncio
async def test_concurrent_seals_create_one_snapshot(client, analyst_headers):
    created = await client.post(
        "/api/v1/cases", headers=analyst_headers,
        json={"case_number": "REVIEW-5", "name": "并发封存"},
    )
    case_id = created.json()["id"]
    responses = await asyncio.gather(*[
        client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)
        for _ in range(2)
    ])
    assert [response.status_code for response in responses] == [200, 200]
    assert responses[0].json()["chain_tip"] == responses[1].json()["chain_tip"]


def test_signing_key_provisioning_is_race_safe(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path))
    barrier = Barrier(2)

    def load():
        barrier.wait()
        return get_signing_keys()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(load)
        second = pool.submit(load)
        private_key, public_key = first.result()
        other_private, other_public = second.result()
    assert private_key == other_private
    assert public_key == other_public
    assert sm2_verify(public_key, b"key-race", __import__(
        "server.integrity.crypto", fromlist=["sm2_sign"]
    ).sm2_sign(private_key, b"key-race"))


def test_signing_key_mismatch_is_rejected(monkeypatch, tmp_path):
    from server.integrity.crypto import generate_sm2_keypair
    root = tmp_path / "integrity"
    root.mkdir()
    private_key, _ = generate_sm2_keypair()
    _, public_key = generate_sm2_keypair()
    (root / "sm2_private.pem").write_text(private_key, encoding="utf-8")
    (root / "sm2_public.pem").write_text(public_key, encoding="utf-8")
    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path))
    with pytest.raises(ValueError, match="密钥.*不匹配"):
        get_signing_keys()
