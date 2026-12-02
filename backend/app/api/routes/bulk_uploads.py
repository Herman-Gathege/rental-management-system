"""
Bulk upload endpoints — Sprint 7 cleanup (Batch 2).

Landlord only. Three entities supported now: properties, units, tenants.

  GET  /bulk-uploads/properties/template        → download CSV template
  GET  /bulk-uploads/properties/template.xlsx   → download Excel template
  POST /bulk-uploads/properties/preview         → validate, no writes (Sprint 7.5)
  POST /bulk-uploads/properties                 → upload properties CSV or XLSX
  GET  /bulk-uploads/units/template             → download CSV template
  GET  /bulk-uploads/units/template.xlsx        → download Excel template
  POST /bulk-uploads/units/preview              → validate, no writes (Sprint 7.5)
  POST /bulk-uploads/units                      → upload units CSV or XLSX
  GET  /bulk-uploads/tenants/template           → download CSV template
  GET  /bulk-uploads/tenants/template.xlsx      → download Excel template
  POST /bulk-uploads/tenants/preview            → validate, no writes
  POST /bulk-uploads/tenants                    → upload tenants CSV or XLSX
  GET  /bulk-uploads/historical/template.xlsx   → historical import template (Sprint 7.5)
  POST /bulk-uploads/historical/preview         → validate history, no writes (Sprint 7.5)
  POST /bulk-uploads/historical/commit          → import history, all-or-nothing (Sprint 7.5)
"""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, File
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.core.roles import LANDLORD
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.services import bulk_upload_service
from app.services import historical_import_service
from app.services.audit_service import log_action

router = APIRouter(prefix="/bulk-uploads", tags=["Bulk Uploads"])

# 2 MB cap. A properties or units CSV is tiny — hundreds of KB tops even
# for large portfolios. Anything bigger is either a mistake (wrong file
# type) or abuse. Keeps memory bounded.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {"csv", "xlsx"}


# ─── Dep: landlord only ──────────────────────────────────────────────────

def require_landlord(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Bulk uploads are admin work — only landlords are allowed for MVP.
    Returns (user, membership, db) so the route can pull org_id from
    membership without a second lookup."""
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    if membership.role.name != LANDLORD:
        raise HTTPException(
            status_code=403,
            detail="Only landlords can perform bulk uploads",
        )
    return user, membership, db


async def _read_upload(file: UploadFile) -> bytes:
    filename = file.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type '.{ext}'. "
                f"Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}"
            ),
        )

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="File is empty")
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum size of {MAX_UPLOAD_BYTES // 1024 // 1024} MB",
        )
    return contents


# ─── Templates ───────────────────────────────────────────────────────────

@router.get("/properties/template")
def download_properties_template(deps=Depends(require_landlord)):
    """Returns a CSV with the header row and a couple of example rows so
    the user has a concrete starting point."""
    csv_text = bulk_upload_service.get_properties_template_csv()
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="properties-template.csv"'
        },
    )


@router.get("/properties/template.xlsx")
def download_properties_template_xlsx(deps=Depends(require_landlord)):
    """Returns an Excel workbook with the header row and a couple of example rows."""
    xlsx_bytes = bulk_upload_service.get_properties_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="properties-template.xlsx"'
        },
    )


@router.get("/units/template")
def download_units_template(deps=Depends(require_landlord)):
    csv_text = bulk_upload_service.get_units_template_csv()
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="units-template.csv"'
        },
    )


@router.get("/units/template.xlsx")
def download_units_template_xlsx(deps=Depends(require_landlord)):
    xlsx_bytes = bulk_upload_service.get_units_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="units-template.xlsx"'
        },
    )


# ─── Previews (read-only, Sprint 7.5) ────────────────────────────────────

@router.post("/properties/preview")
async def preview_properties(
    file: UploadFile = File(...),
    deps=Depends(require_landlord),
):
    """Validate a properties file without writing anything."""
    user, membership, db = deps
    contents = await _read_upload(file)
    return bulk_upload_service.build_properties_preview(
        db, membership.organization_id, contents
    )


@router.post("/units/preview")
async def preview_units(
    file: UploadFile = File(...),
    deps=Depends(require_landlord),
):
    """Validate a units file without writing anything."""
    user, membership, db = deps
    contents = await _read_upload(file)
    return bulk_upload_service.build_units_preview(
        db, membership.organization_id, contents
    )


# ─── Uploads ─────────────────────────────────────────────────────────────

@router.post("/properties")
async def upload_properties(
    file: UploadFile = File(...),
    deps=Depends(require_landlord),
):
    user, membership, db = deps
    contents = await _read_upload(file)

    result = bulk_upload_service.parse_and_import_properties(
        db, membership.organization_id, contents
    )

    # Audit the bulk operation itself (individual entities aren't logged —
    # the aggregate is what matters for a bulk import).
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=user.id,
        action="bulk_create",
        entity_type="property",
        entity_id=str(uuid.uuid4()),
        description=(
            f"Bulk property upload: {len(result.imported)} imported, "
            f"{len(result.skipped)} skipped, {result.total_rows} total"
        ),
        new_values={
            "imported_count": len(result.imported),
            "skipped_count": len(result.skipped),
            "total_rows": result.total_rows,
        },
    )

    db.commit()
    return result.to_dict()


@router.post("/units")
async def upload_units(
    file: UploadFile = File(...),
    deps=Depends(require_landlord),
):
    user, membership, db = deps
    contents = await _read_upload(file)

    result = bulk_upload_service.parse_and_import_units(
        db, membership.organization_id, contents
    )

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=user.id,
        action="bulk_create",
        entity_type="unit",
        entity_id=str(uuid.uuid4()),
        description=(
            f"Bulk unit upload: {len(result.imported)} imported, "
            f"{len(result.skipped)} skipped, {result.total_rows} total"
        ),
        new_values={
            "imported_count": len(result.imported),
            "skipped_count": len(result.skipped),
            "total_rows": result.total_rows,
        },
    )

    db.commit()
    return result.to_dict()


@router.get("/tenants/template")
def download_tenants_template(deps=Depends(require_landlord)):
    csv_text = bulk_upload_service.get_tenants_template_csv()
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="tenants-template.csv"'
        },
    )


@router.get("/tenants/template.xlsx")
def download_tenants_template_xlsx(deps=Depends(require_landlord)):
    xlsx_bytes = bulk_upload_service.get_tenants_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="tenants-template.xlsx"'
        },
    )


@router.post("/tenants/preview")
async def preview_tenants(
    file: UploadFile = File(...),
    deps=Depends(require_landlord),
):
    user, membership, db = deps
    contents = await _read_upload(file)

    preview = bulk_upload_service.build_tenant_preview(
        db, membership.organization_id, contents
    )

    return preview


@router.post("/tenants")
async def upload_tenants(
    file: UploadFile = File(...),
    deps=Depends(require_landlord),
):
    user, membership, db = deps
    contents = await _read_upload(file)

    result = bulk_upload_service.parse_and_import_tenants(
        db, membership.organization_id, contents,
        inspector_user_id=user.id,
    )

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=user.id,
        action="bulk_create",
        entity_type="tenant",
        entity_id=str(uuid.uuid4()),
        description=(
            f"Bulk tenant upload: {len(result.imported)} imported, "
            f"{len(result.skipped)} skipped, {result.total_rows} total"
        ),
        new_values={
            "imported_count": len(result.imported),
            "skipped_count": len(result.skipped),
            "total_rows": result.total_rows,
        },
    )

    db.commit()
    return result.to_dict()


# ─── Historical import (Sprint 7.5, workstream A) ────────────────────────
#
# Past tenants, dated leases, generated rent charges, deposits and payments
# from the AlphaOne historical template (.xlsx). Preview writes nothing.
# Commit re-validates the same file server-side and refuses if ANY row has
# an error — all-or-nothing, one transaction. No tenant notifications.

def _check_cutoff(cutoff_date: date) -> None:
    if cutoff_date > date.today():
        raise HTTPException(
            status_code=400,
            detail="The cut-off date can't be in the future.",
        )


@router.get("/historical/template.xlsx")
def download_historical_template(deps=Depends(require_landlord)):
    xlsx_bytes = historical_import_service.get_historical_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="historical-import-template.xlsx"'
        },
    )


@router.post("/historical/preview")
async def preview_historical(
    file: UploadFile = File(...),
    cutoff_date: date = Form(...),
    deps=Depends(require_landlord),
):
    user, membership, db = deps
    _check_cutoff(cutoff_date)
    contents = await _read_upload(file)
    try:
        return historical_import_service.build_preview(
            db, membership.organization_id, contents, cutoff_date
        )
    except historical_import_service.ImportFileError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/historical/commit")
async def commit_historical(
    file: UploadFile = File(...),
    cutoff_date: date = Form(...),
    deps=Depends(require_landlord),
):
    user, membership, db = deps
    _check_cutoff(cutoff_date)
    contents = await _read_upload(file)

    try:
        result = historical_import_service.commit_import(
            db, membership.organization_id, user.id, contents, cutoff_date
        )
    except (
        historical_import_service.ImportFileError,
        historical_import_service.ImportBlocked,
    ) as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        db.rollback()
        raise

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=user.id,
        action="bulk_create",
        entity_type="historical_import",
        entity_id=str(uuid.uuid4()),
        description=(
            f"Historical import (cut-off {cutoff_date}, file {file.filename}): "
            f"{result['leases_created']} leases, {result['rent_charges_created']} rent charges, "
            f"{result['payments_created']} payments, {result['tenants_created']} new tenants"
        ),
        new_values={
            "cutoff_date": cutoff_date.isoformat(),
            "filename": file.filename,
            "tenants_created": result["tenants_created"],
            "leases_created": result["leases_created"],
            "leases_existing_updated": result["leases_existing_updated"],
            "rent_charges_created": result["rent_charges_created"],
            "deposit_charges_created": result["deposit_charges_created"],
            "payments_created": result["payments_created"],
            "payments_skipped_duplicate": result["payments_skipped_duplicate"],
            "totals": result["totals"],
        },
    )

    db.commit()
    return result
