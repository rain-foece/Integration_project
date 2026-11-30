import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from sqlalchemy.ext.asyncio import AsyncSession

from server.models import get_db
from server.middleware.rbac import require_roles
from server.routers.error_handlers import AppError
from server.integrity.seal import EvidenceIntegrityError, get_case_integrity, seal_case
from server.integrity.package import export_case_package
from server.utils.client_context import get_actor, get_client_ip

router = APIRouter(prefix="/cases", tags=["证据链"], dependencies=[Depends(require_roles("admin", "analyst", "viewer"))])


@router.post("/{case_id}/seal", dependencies=[Depends(require_roles("admin", "analyst"))])
async def seal_case_endpoint(case_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    try:
        seal = await seal_case(db, case_id, get_actor(request), get_client_ip(request))
    except ValueError as exc:
        raise AppError(code="CASE_NOT_FOUND", message=str(exc), status_code=404) from exc
    except EvidenceIntegrityError as exc:
        raise AppError(code="EVIDENCE_INTEGRITY_ERROR", message=str(exc), status_code=409) from exc
    return await get_case_integrity(db, case_id)


@router.get("/{case_id}/package")
async def package_endpoint(case_id: int, db: AsyncSession = Depends(get_db)):
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as temporary:
        output = Path(temporary.name)
    try:
        await export_case_package(db, case_id, output)
    except EvidenceIntegrityError as exc:
        output.unlink(missing_ok=True)
        raise AppError(code="EVIDENCE_INTEGRITY_ERROR", message=str(exc), status_code=409) from exc
    except ValueError as exc:
        output.unlink(missing_ok=True)
        raise AppError(code="PACKAGE_EXPORT_ERROR", message=str(exc), status_code=400) from exc
    return FileResponse(
        output, media_type="application/zip", filename=f"case-{case_id}-sealed.zip",
        background=BackgroundTask(output.unlink, missing_ok=True),
    )


@router.get("/{case_id}/integrity")
async def integrity_endpoint(case_id: int, db: AsyncSession = Depends(get_db)):
    return await get_case_integrity(db, case_id)
