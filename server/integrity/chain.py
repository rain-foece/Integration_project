import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Sequence

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from server.integrity.canonical import canonical_json, sha256_hex
from server.models.audit_log import AuditLog

GENESIS_HASH = "0" * 64


def _datetime_text(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _hash_payload(record: AuditLog) -> dict:
    return {
        "seq": record.seq,
        "case_id": record.case_id,
        "action": record.action,
        "detail": record.detail,
        "operator": record.operator,
        "ip_address": record.ip_address,
        "created_at": _datetime_text(record.created_at),
        "prev_hash": record.prev_hash,
    }


def record_hash(record: AuditLog) -> str:
    return sha256_hex(canonical_json(_hash_payload(record)))


@dataclass(frozen=True)
class ChainVerificationResult:
    valid: bool
    first_broken_seq: int | None = None
    reason: str | None = None


def verify_chain(records: Sequence[AuditLog]) -> ChainVerificationResult:
    previous = GENESIS_HASH
    for expected, record in enumerate(records, 1):
        if record.seq != expected:
            return ChainVerificationResult(False, record.seq or expected, "sequence mismatch")
        if record.prev_hash != previous:
            return ChainVerificationResult(False, record.seq, "previous hash mismatch")
        if record.record_hash != record_hash(record):
            return ChainVerificationResult(False, record.seq, "record hash mismatch")
        previous = record.record_hash
    return ChainVerificationResult(True)


async def _append_once(db: AsyncSession, *, case_id, action, detail, operator, ip_address) -> AuditLog:
    # Acquire SQLite's writer lock before reading the chain head to serialize appenders.
    await db.execute(text("UPDATE audit_logs SET seq = seq WHERE 0"))
    maximum = await db.execute(select(func.max(AuditLog.seq)))
    seq = (maximum.scalar() or 0) + 1
    last = await db.execute(select(AuditLog).where(AuditLog.seq == seq - 1))
    previous = last.scalar_one_or_none()
    record = AuditLog(
        seq=seq,
        case_id=case_id,
        action=action,
        detail=detail,
        operator=operator,
        ip_address=ip_address,
        prev_hash=previous.record_hash if previous else GENESIS_HASH,
        created_at=datetime.now(timezone.utc),
        integrity_status="valid",
    )
    record.record_hash = record_hash(record)
    db.add(record)
    await db.flush()
    return record


async def append_audit_log(
    db: AsyncSession,
    case_id: int | None,
    action: str,
    detail: dict | None,
    operator: str | None,
    ip_address: str | None,
) -> AuditLog:
    for attempt in range(5):
        try:
            async with db.begin_nested():
                return await _append_once(
                    db, case_id=case_id, action=action, detail=detail,
                    operator=operator, ip_address=ip_address,
                )
        except (IntegrityError, OperationalError) as exc:
            message = str(exc).lower()
            if "locked" not in message and "unique" not in message:
                raise
            if attempt == 4:
                raise
            await asyncio_sleep(attempt + 1)
    raise RuntimeError("unreachable")


async def asyncio_sleep(attempt: int) -> None:
    import asyncio
    await asyncio.sleep(0.01 * attempt)
