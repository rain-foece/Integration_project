import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from server.integrity.canonical import canonical_json, sha256_hex
from server.integrity.crypto import sm2_sign
from server.integrity.keys import get_signing_keys
from server.integrity.merkle import merkle_proof
from server.integrity.seal import EvidenceIntegrityError, get_case_seal
from server.models.audit_log import AuditLog
from server.models.case import Case
from server.models.evidence import Evidence
from verifier.core import VerificationReport, verify_package


def _datetime_text(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


async def export_case_package(db: AsyncSession, case_id: int, output_path: str | Path) -> Path:
    seal = await get_case_seal(db, case_id)
    if seal is None:
        raise ValueError("案件尚未封存，无法导出封存包")
    case = (await db.execute(select(Case).where(Case.id == case_id))).scalar_one()
    records = (await db.execute(
        select(AuditLog).where(AuditLog.case_id == case_id).order_by(AuditLog.seq)
    )).scalars().all()
    if not records or records[-1].record_hash != seal.chain_tip:
        raise ValueError("案件审计记录与封存状态不一致")
    evidence_items = (await db.execute(select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.id))).scalars().all()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    private_key, public_key = get_signing_keys()
    if public_key != seal.public_key:
        raise ValueError("封存公钥与当前签名密钥不匹配")

    audit = [{
        "seq": record.seq, "case_id": record.case_id, "action": record.action,
        "detail": record.detail, "operator": record.operator, "ip_address": record.ip_address,
        "created_at": _datetime_text(record.created_at), "prev_hash": record.prev_hash,
        "record_hash": record.record_hash,
    } for record in records]
    leaves = [record.record_hash.encode("ascii") for record in records]
    proof = merkle_proof(leaves, len(leaves) - 1)
    merkle = {"root": seal.merkle_root, "index": proof.index, "siblings": list(proof.siblings)}
    seal_data = {
        "case_id": seal.case_id, "merkle_root": seal.merkle_root, "chain_tip": seal.chain_tip,
        "signature": seal.signature, "public_key": seal.public_key,
        "timestamp_status": seal.timestamp_status, "timestamp_serial": seal.timestamp_serial,
        "timestamp_time": seal.timestamp_time, "sealed_at": _datetime_text(seal.sealed_at),
        "sealed_by": seal.sealed_by, "audit_base_seq": records[0].seq,
    }
    evidence_manifest = []
    evidence_files = {}
    for evidence in evidence_items:
        source = Path(evidence.file_path)
        if not source.is_file():
            raise ValueError(f"证据文件不存在: evidence_id={evidence.id}")
        data = source.read_bytes()
        if len(data) != evidence.file_size or sha256_hex(data) != evidence.sha256_hash:
            raise EvidenceIntegrityError(f"证据文件已变更，与注册摘要不一致: evidence_id={evidence.id}")
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", source.name)
        member = f"evidence/{evidence.id}_{safe_name}"
        evidence_files[member] = data
        evidence_manifest.append({
            "id": evidence.id, "name": evidence.name, "file_type": evidence.file_type,
            "file_size": evidence.file_size, "sha256_hash": evidence.sha256_hash, "member": member,
        })
    files = {
        "audit.json": canonical_json(audit), "merkle.json": canonical_json(merkle),
        "seal.json": canonical_json(seal_data), "public_key.pem": public_key.encode(),
        "signature.txt": (seal.signature + "\n").encode("ascii"), **evidence_files,
    }
    if seal.timestamp_status == "tsa":
        if not seal.timestamp_token or not seal.timestamp_ca:
            raise ValueError("TSA 封存缺少 token 或信任根")
        files["timestamp.hex"] = seal.timestamp_token.encode("ascii")
        files["timestamp_ca.pem"] = seal.timestamp_ca.encode("utf-8")
    manifest = {
        "format": "integrity-evidence-package", "version": 1, "case_id": case_id,
        "case_number": case.case_number, "case_name": case.name,
        "created_at": datetime.now(timezone.utc).isoformat(), "evidence": evidence_manifest,
        "files": [{"name": name, "size": len(data), "sha256": sha256_hex(data)} for name, data in sorted(files.items())],
    }
    manifest["package_signature"] = sm2_sign(private_key, canonical_json(manifest))
    files["manifest.json"] = canonical_json(manifest)
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(name, data)
    return output_path


def verify_case_package(package_path: str | Path, public_key_pem: str | None = None) -> VerificationReport:
    return verify_package(package_path, public_key_pem=public_key_pem)
