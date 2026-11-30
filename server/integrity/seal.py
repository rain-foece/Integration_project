import hashlib
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from server.config import settings
from server.integrity.canonical import canonical_json
from server.integrity.chain import append_audit_log, verify_chain
from server.integrity.crypto import sm2_sign
from server.integrity.keys import get_signing_keys
from server.integrity.merkle import merkle_root
from server.integrity.tsa import request_timestamp
from server.models.audit_log import AuditLog
from server.models.case import Case, CaseStatus
from server.models.case_seal import CaseSeal
from server.models.evidence import Evidence


class CaseSealedError(RuntimeError):
    pass


class EvidenceIntegrityError(RuntimeError):
    pass


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


async def lock_case(db: AsyncSession, case_id: int) -> None:
    await db.execute(update(Case).where(Case.id == case_id).values(id=Case.id))


async def ensure_case_writable(db: AsyncSession, case_id: int) -> None:
    await lock_case(db, case_id)
    seal = await db.execute(select(CaseSeal.id).where(CaseSeal.case_id == case_id))
    if seal.scalar_one_or_none() is not None:
        raise CaseSealedError(f"案件已封存，禁止修改: case_id={case_id}")


async def validate_case_evidence(db: AsyncSession, case_id: int) -> None:
    records = (await db.execute(select(Evidence).where(Evidence.case_id == case_id))).scalars().all()
    for evidence in records:
        source = Path(evidence.file_path)
        if not source.is_file():
            raise EvidenceIntegrityError(f"证据文件不存在: evidence_id={evidence.id}")
        digest = hashlib.sha256()
        size = 0
        with source.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                digest.update(chunk)
        if size != evidence.file_size or digest.hexdigest() != evidence.sha256_hash:
            raise EvidenceIntegrityError(f"证据文件已变更，与注册摘要不一致: evidence_id={evidence.id}")


async def get_case_seal(db: AsyncSession, case_id: int) -> CaseSeal | None:
    result = await db.execute(select(CaseSeal).where(CaseSeal.case_id == case_id))
    return result.scalar_one_or_none()


def seal_signature_payload(seal: CaseSeal) -> bytes:
    sealed_at = seal.sealed_at
    if sealed_at.tzinfo is None:
        sealed_at = sealed_at.replace(tzinfo=timezone.utc)
    return canonical_json({
        "case_id": seal.case_id,
        "merkle_root": seal.merkle_root,
        "chain_tip": seal.chain_tip,
        "sealed_at": sealed_at.astimezone(timezone.utc).isoformat(),
    })


async def seal_case(db: AsyncSession, case_id: int, operator: str | None, ip_address: str | None) -> CaseSeal:
    await lock_case(db, case_id)
    existing = await get_case_seal(db, case_id)
    if existing:
        return existing
    result = await db.execute(select(Case).where(Case.id == case_id))
    case = result.scalar_one_or_none()
    if not case:
        raise ValueError(f"案件不存在: case_id={case_id}")
    await validate_case_evidence(db, case_id)
    await append_audit_log(db, case_id, "case_sealed", {"case_id": case_id}, operator, ip_address)
    records = (await db.execute(select(AuditLog).where(AuditLog.case_id == case_id).order_by(AuditLog.seq))).scalars().all()
    verification = verify_chain((await db.execute(select(AuditLog).order_by(AuditLog.seq))).scalars().all())
    if not verification.valid:
        raise RuntimeError("审计链验证失败，禁止封存")
    root = merkle_root([record.record_hash.encode("ascii") for record in records])
    sealed_at = datetime.now(timezone.utc)
    seal = CaseSeal(
        case_id=case_id, merkle_root=root, chain_tip=records[-1].record_hash,
        sealed_at=sealed_at, sealed_by=operator,
    )
    private_key, seal.public_key = get_signing_keys()
    seal.signature = sm2_sign(private_key, seal_signature_payload(seal))
    timestamp = request_timestamp(seal_signature_payload(seal), timeout=settings.TSA_TIMEOUT)
    seal.timestamp_status = timestamp.status
    seal.timestamp_token = timestamp.token_hex
    seal.timestamp_ca = timestamp.ca_pem
    seal.timestamp_serial = timestamp.serial_number
    seal.timestamp_time = timestamp.issued_at
    case.status = CaseStatus.CLOSED
    db.add(seal)
    await db.flush()
    return seal


async def get_case_integrity(db: AsyncSession, case_id: int) -> dict:
    result = await db.execute(select(AuditLog).order_by(AuditLog.seq))
    verification = verify_chain(result.scalars().all())
    seal = await get_case_seal(db, case_id)
    return {
        "case_id": case_id,
        "sealed": seal is not None,
        "chain_valid": verification.valid,
        "first_broken_seq": verification.first_broken_seq,
        "merkle_root": seal.merkle_root if seal else None,
        "chain_tip": seal.chain_tip if seal else None,
        "signature": seal.signature if seal else None,
        "public_key": seal.public_key if seal else None,
        "sealed_at": _utc_iso(seal.sealed_at) if seal else None,
        "timestamp_status": seal.timestamp_status if seal else None,
    }
