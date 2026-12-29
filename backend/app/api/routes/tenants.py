# backend/app/api/routes/tenants.py
#
# Dec 2026 — role scoping (services/access_scope.py):
#   - list / get / documents: landlord sees the whole org; finance and
#     property managers only tenants with a lease in their assigned
#     properties; a tenant only their own record (the /me/* endpoints are
#     unchanged).
#   - create: landlord or property manager. Update and documents: landlord,
#     or a property manager for tenants in their scope. Delete: landlord only.
#
# Dec 2026 (Item 7): delete now refuses a tenant with ANY lease history (not
# only an active lease) — their leases, charges and payments are money
# history. Other links give a clear 400 instead of a 500.
import re
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import uuid

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.core.encryption import blind_index
from app.core.file_validation import read_document_upload
from app.core.roles import LANDLORD, PROPERTY_MANAGER
from app.services.access_scope import (
    require_role,
    require_tenant_write,
    tenant_visible,
    visible_tenant_ids,
)
from app.models.users import User
from app.models.role import Role
from app.models.organization_member import OrganizationMember
from app.models.tenant import Tenant
from app.models.tenant_document import TenantDocument
from app.models.lease import Lease
from app.schemas.rental import TenantCreate, TenantUpdate
from app.services.audit_service import log_action
from app.services.s3_service import upload_file
from app.services.tenant_validation import check_tenant_uniqueness

router = APIRouter(prefix="/tenants", tags=["Tenants"])

# Allowed values for TenantDocument.document_type — shared by the owner/PM
# upload endpoint and the tenant self-service endpoint so they never drift.
ALLOWED_DOCUMENT_TYPES = [
    "national_id_front",
    "national_id_back",
    "passport_biodata",
    "other",
]

# Types limited to ONE document per tenant — re-uploading one of these replaces
# the previous file. "other" is intentionally excluded (a tenant may keep
# several miscellaneous documents).
SINGLETON_DOCUMENT_TYPES = {
    "national_id_front",
    "national_id_back",
    "passport_biodata",
}


def get_user_org(user: User, db: Session):
    """Helper: get the current user's org membership or raise 403."""
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    return membership


def _resolve_my_tenant(user: User, membership: OrganizationMember, db: Session) -> Tenant:
    """Resolve the tenant record linked to the logged-in user (tenants.user_id),
    scoped to their organization. Used by the /me/* self-service endpoints so a
    tenant can only ever act on THEIR OWN record."""
    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.user_id == user.id,
            Tenant.organization_id == membership.organization_id,
        )
        .first()
    )
    if not tenant:
        raise HTTPException(
            status_code=404,
            detail="No tenant record is linked to this account.",
        )
    return tenant


# ─── Sprint 7 cleanup: reject a landlord's phone as a tenant phone ─────────
#
# A landlord should never appear as a tenant against their own portfolio.
# The most common way that happens is a landlord accidentally typing their
# OWN phone into a tenant record. This catches it at create/update time.
#
# Scope: same-organization only. A landlord in another org may coincidentally
# share a phone with your tenant, and cross-org checks would leak info about
# other people. Both `phone` and `alternative_phone` are checked.
#
# Comparison is normalised — "0704 123 456", "+254704123456", and
# "254704123456" all reduce to "704123456" for equality, so different-looking
# forms of the same number still match. See _normalize_phone below.

def _normalize_phone(phone: str) -> str:
    """Reduce a phone to its canonical Kenya subscriber form (9 digits) for
    equality comparison. Strips non-digits, then removes a leading '254'
    (country code) or leading '0'. Empty/None → empty string."""
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("254"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]
    return digits


def _reject_if_landlord_phone(db: Session, org_id: str, phone: str) -> None:
    """Raise 400 if `phone` matches any landlord's phone in the same org.
    No-op for empty/None phones. Comparison is format-normalised via
    _normalize_phone."""
    if not phone:
        return
    target = _normalize_phone(phone)
    if not target:
        return

    landlord_phones = (
        db.query(User.phone)
        .join(OrganizationMember, OrganizationMember.user_id == User.id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .filter(
            OrganizationMember.organization_id == org_id,
            Role.name == LANDLORD,
            User.phone.isnot(None),
        )
        .all()
    )

    for (existing_phone,) in landlord_phones:
        if _normalize_phone(existing_phone) == target:
            raise HTTPException(
                status_code=400,
                detail=(
                    "This phone number belongs to a landlord in this "
                    "organization and cannot be used as a tenant phone."
                ),
            )


def _document_dict(d: TenantDocument) -> dict:
    return {
        "id": d.id,
        "tenant_id": d.tenant_id,
        "document_type": d.document_type,
        "file_url": d.file_url,
        "original_filename": d.original_filename,
        "uploaded_at": d.uploaded_at,
    }


def tenant_dict(tenant, db=None):
    """Build tenant response dict — full profile including documents if db provided."""
    base = {
        "id": tenant.id,
        "organization_id": tenant.organization_id,

        # Personal
        "full_name": tenant.full_name,
        "email": tenant.email,
        "phone": tenant.phone,
        "alternative_phone": tenant.alternative_phone,
        "id_number": tenant.id_number,
        "emergency_contact": tenant.emergency_contact,

        # Next of kin
        "next_of_kin_name": tenant.next_of_kin_name,
        "next_of_kin_relationship": tenant.next_of_kin_relationship,
        "next_of_kin_phone": tenant.next_of_kin_phone,
        "next_of_kin_alt_phone": tenant.next_of_kin_alt_phone,
        "next_of_kin_email": tenant.next_of_kin_email,

        # Employer
        "employer_name": tenant.employer_name,
        "employer_location": tenant.employer_location,
        "employer_phone": tenant.employer_phone,
        "employer_email": tenant.employer_email,

        "created_at": tenant.created_at,
        "has_active_lease": False,
    }

    # Include documents if requested
    if db is not None:
        docs = (
            db.query(TenantDocument)
            .filter(TenantDocument.tenant_id == tenant.id)
            .order_by(TenantDocument.uploaded_at.desc())
            .all()
        )
        base["documents"] = [
            {
                "id": d.id,
                "document_type": d.document_type,
                "file_url": d.file_url,
                "original_filename": d.original_filename,
                "uploaded_at": d.uploaded_at,
            }
            for d in docs
        ]
        has_active = db.query(Lease).filter(
            Lease.tenant_id == tenant.id, Lease.status == "active"
        ).first() is not None
        base["has_active_lease"] = has_active

    return base


# ─── Create Tenant ───

@router.post("/")
def create_tenant(
    payload: TenantCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)
    # Dec 2026 role scoping: landlord or property manager only.
    require_role(membership, LANDLORD, PROPERTY_MANAGER)

    # Sprint 6.2 (#5): reject duplicate phone / alt phone / email / id_number
    # within this organization (non-empty values only).
    check_tenant_uniqueness(
        db,
        membership.organization_id,
        phone=payload.phone,
        alternative_phone=payload.alternative_phone,
        email=payload.email,
        id_number=payload.id_number,
    )

    # Sprint 7 cleanup: reject if the phone belongs to a landlord in this org.
    # Both primary and alternative phones — a landlord's own number should
    # never appear on a tenant record no matter which slot it lands in.
    _reject_if_landlord_phone(db, membership.organization_id, payload.phone)
    _reject_if_landlord_phone(db, membership.organization_id, payload.alternative_phone)

    tenant = Tenant(
        id=str(uuid.uuid4()),
        organization_id=membership.organization_id,

        # Personal
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        alternative_phone=payload.alternative_phone,
        id_number=payload.id_number,
        emergency_contact=payload.emergency_contact,

        # Next of kin
        next_of_kin_name=payload.next_of_kin_name,
        next_of_kin_relationship=payload.next_of_kin_relationship,
        next_of_kin_phone=payload.next_of_kin_phone,
        next_of_kin_alt_phone=payload.next_of_kin_alt_phone,
        next_of_kin_email=payload.next_of_kin_email,

        # Employer
        employer_name=payload.employer_name,
        employer_location=payload.employer_location,
        employer_phone=payload.employer_phone,
        employer_email=payload.employer_email,
    )
    db.add(tenant)
    db.flush()

    # Audit log — note: phone/email are the plaintext payload values here, not
    # the encrypted DB values. The audit_logs table itself is not encrypted;
    # if it needs to be, that's a Sprint 8 exercise.
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="create",
        entity_type="tenant",
        entity_id=tenant.id,
        description=f"Created tenant: {payload.full_name}",
        new_values={
            "full_name": payload.full_name,
            "phone": payload.phone,
            "email": payload.email,
        },
    )

    db.commit()
    db.refresh(tenant)

    return tenant_dict(tenant, db)


# ─── List Tenants ───
#
# Sprint 7 MVP-1 note on search: phone / email / id_number are now encrypted
# with a random IV each write, so `Tenant.phone.ilike(...)` no longer works.
# We now do:
#   - name search: unchanged, plain ilike on full_name
#   - phone/email/id search: hash lookup on the *_hash columns when the query
#     "looks like" a phone number, email, or ID (heuristic below)
# Substring/partial matches on encrypted fields are gone — that's the honest
# cost of encryption. Users searching "0712" will now only get name matches;
# users typing the whole phone number will still find the tenant.

_PHONE_RE = re.compile(r"^\+?[\d\s\-]{7,20}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ID_RE = re.compile(r"^\d{5,10}$")  # Kenyan national IDs are 7-8 digits; leave slack


def _search_filters(search: str):
    """
    Given a search term, return a list of SQLAlchemy filter clauses to OR
    together. Always includes an ilike on full_name; also includes a hash
    equality on whichever encrypted field the term "looks like".

    A stripped phone (digits only, ignoring spaces/dashes/leading +) is what
    we hash — matching how the tenant would have typed it on entry (users
    aren't consistent about spacing).
    """
    clauses = [Tenant.full_name.ilike(f"%{search}%")]

    s = search.strip()
    if not s:
        return clauses

    # Email
    if _EMAIL_RE.match(s):
        h = blind_index(s)
        if h:
            clauses.append(Tenant.email_hash == h)

    # Phone: normalise to digits-only for hashing (blind_index will also lower,
    # which is a no-op on digits). We hash BOTH the raw and the digits-only
    # form because tenants might have been entered with either.
    if _PHONE_RE.match(s):
        clauses.append(Tenant.phone_hash == blind_index(s))
        clauses.append(Tenant.alternative_phone_hash == blind_index(s))
        digits_only = re.sub(r"[\s\-+]", "", s)
        if digits_only and digits_only != s:
            clauses.append(Tenant.phone_hash == blind_index(digits_only))
            clauses.append(Tenant.alternative_phone_hash == blind_index(digits_only))

    # National ID (numeric-only, short)
    if _ID_RE.match(s):
        clauses.append(Tenant.id_number_hash == blind_index(s))

    return clauses


@router.get("/")
def list_tenants(
    search: str = Query(None, description="Search by name; exact match on full phone / email / ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    query = db.query(Tenant).filter(
        Tenant.organization_id == membership.organization_id
    )

    # Dec 2026 role scoping.
    allowed = visible_tenant_ids(db, current_user, membership)
    if allowed is not None:
        if not allowed:
            return []
        query = query.filter(Tenant.id.in_(allowed))

    if search:
        clauses = _search_filters(search)
        if clauses:
            query = query.filter(or_(*clauses))

    tenants = query.order_by(Tenant.created_at.desc()).all()

    return [tenant_dict(t, db) for t in tenants]


# ─── My Documents (tenant self-service) ───
#
# These resolve the tenant from the logged-in user (Tenant.user_id), so a
# tenant can only ever list / upload / delete THEIR OWN documents — unlike the
# /{tenant_id}/documents endpoints below, which are owner/PM tools keyed on a
# tenant id. They are declared BEFORE the /{tenant_id} routes so the literal
# path "me" is not captured as a {tenant_id} path parameter.

@router.get("/me/documents")
def list_my_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)
    tenant = _resolve_my_tenant(current_user, membership, db)

    documents = (
        db.query(TenantDocument)
        .filter(TenantDocument.tenant_id == tenant.id)
        .order_by(TenantDocument.uploaded_at.desc())
        .all()
    )
    return [_document_dict(d) for d in documents]


@router.post("/me/documents")
async def upload_my_document(
    document_type: str = Form(..., description="national_id_front, national_id_back, passport_biodata, other"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)
    tenant = _resolve_my_tenant(current_user, membership, db)

    if document_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Document type must be one of: {ALLOWED_DOCUMENT_TYPES}",
        )

    # Sprint 7 follow-up: bounded read + extension + magic-byte + filename
    # sanitization. Rejects oversize / mismatched / renamed / path-traversal
    # filenames before we hit S3. See app/core/file_validation.py.
    validated = await read_document_upload(file)
    s3_key = (
        f"tenant-documents/{tenant.id}/{uuid.uuid4()}-{validated.safe_filename}"
    )

    try:
        file_url = upload_file(s3_key, validated.content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

    # Singleton ID types replace any previous document of the same type.
    if document_type in SINGLETON_DOCUMENT_TYPES:
        for _old in (
            db.query(TenantDocument)
            .filter(
                TenantDocument.tenant_id == tenant.id,
                TenantDocument.document_type == document_type,
            )
            .all()
        ):
            db.delete(_old)

    document = TenantDocument(
        id=str(uuid.uuid4()),
        tenant_id=tenant.id,
        document_type=document_type,
        file_url=file_url,
        original_filename=validated.display_filename,
        uploaded_by_user_id=current_user.id,
    )
    db.add(document)
    db.flush()

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="create",
        entity_type="tenant_document",
        entity_id=document.id,
        description=f"Tenant self-uploaded {document_type}",
        new_values={
            "filename": validated.display_filename,
            "document_type": document_type,
        },
    )

    db.commit()
    db.refresh(document)

    return _document_dict(document)


@router.delete("/me/documents/{document_id}")
def delete_my_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)
    tenant = _resolve_my_tenant(current_user, membership, db)

    document = (
        db.query(TenantDocument)
        .filter(
            TenantDocument.id == document_id,
            TenantDocument.tenant_id == tenant.id,
        )
        .first()
    )
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="delete",
        entity_type="tenant_document",
        entity_id=document.id,
        description=f"Tenant self-deleted {document.document_type}",
    )

    # As with the owner delete, the S3 object is left for a later cleanup job;
    # we only drop the DB reference here.
    db.delete(document)
    db.commit()

    return {"message": "Document deleted"}


# ─── Get Single Tenant ───

@router.get("/{tenant_id}")
def get_tenant(
    tenant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == tenant_id,
            Tenant.organization_id == membership.organization_id
        )
        .first()
    )

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if not tenant_visible(db, current_user, membership, tenant.id):
        raise HTTPException(status_code=404, detail="Tenant not found")

    return tenant_dict(tenant, db)


# ─── Update Tenant ───

@router.put("/{tenant_id}")
def update_tenant(
    tenant_id: str,
    payload: TenantUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == tenant_id,
            Tenant.organization_id == membership.organization_id
        )
        .first()
    )

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    require_tenant_write(db, current_user, membership, tenant.id)

    # Apply updates first (to a dict) so we can validate the RESULTING values.
    update_data = payload.dict(exclude_unset=True)

    # Sprint 6.2 (#5): reject duplicate phone / alt phone / email / id_number
    # within this org. Check the value AFTER the update (fall back to the
    # tenant's current value for fields not being changed), excluding this
    # tenant so it isn't flagged against itself.
    check_tenant_uniqueness(
        db,
        membership.organization_id,
        phone=update_data.get("phone", tenant.phone),
        alternative_phone=update_data.get("alternative_phone", tenant.alternative_phone),
        email=update_data.get("email", tenant.email),
        id_number=update_data.get("id_number", tenant.id_number),
        exclude_tenant_id=tenant.id,
    )

    # Sprint 7 cleanup: reject landlord-phone for phone / alt_phone. Only
    # check fields the caller is actually changing — otherwise a routine
    # name-change update could get blocked by a landlord who happens to
    # have been added AFTER this tenant was created (data-integrity issue
    # to fix separately, not a reason to block unrelated updates).
    if "phone" in update_data:
        _reject_if_landlord_phone(
            db, membership.organization_id, update_data["phone"]
        )
    if "alternative_phone" in update_data:
        _reject_if_landlord_phone(
            db, membership.organization_id, update_data["alternative_phone"]
        )

    # Capture old values for audit
    old_values = {
        "full_name": tenant.full_name,
        "phone": tenant.phone,
        "email": tenant.email,
        "id_number": tenant.id_number,
    }

    # Apply updates
    for key, value in update_data.items():
        setattr(tenant, key, value)

    # Audit log
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="update",
        entity_type="tenant",
        entity_id=tenant.id,
        description=f"Updated tenant: {tenant.full_name}",
        old_values=old_values,
        new_values=update_data,
    )

    db.commit()
    db.refresh(tenant)

    return tenant_dict(tenant, db)


# ─── Delete Tenant ───

@router.delete("/{tenant_id}")
def delete_tenant(
    tenant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == tenant_id,
            Tenant.organization_id == membership.organization_id
        )
        .first()
    )

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    require_tenant_write(db, current_user, membership, tenant.id, roles=(LANDLORD,))

    # Don't delete tenants with active leases
    active_lease = (
        db.query(Lease)
        .filter(Lease.tenant_id == tenant_id, Lease.status == "active")
        .first()
    )
    if active_lease:
        raise HTTPException(status_code=400, detail="Cannot delete tenant with an active lease")
    if db.query(Lease).filter(Lease.tenant_id == tenant_id).first():
        raise HTTPException(
            status_code=400,
            detail="This tenant has lease history (past leases and payments), so they can't be deleted.",
        )

    name = tenant.full_name

    # Audit log
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="delete",
        entity_type="tenant",
        entity_id=tenant.id,
        description=f"Deleted tenant: {name}",
    )

    db.delete(tenant)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"{name} is still linked to other records (such as payments or tickets), so they can't be deleted.",
        )
    db.commit()

    return {"message": "Tenant deleted"}


# ─── Upload Tenant Document (owner / PM, keyed on tenant id) ───

@router.post("/{tenant_id}/documents")
async def upload_tenant_document(
    tenant_id: str,
    document_type: str = Form(..., description="national_id_front, national_id_back, passport_biodata, other"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    # Verify tenant belongs to this org
    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == tenant_id,
            Tenant.organization_id == membership.organization_id
        )
        .first()
    )
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    require_tenant_write(db, current_user, membership, tenant.id)

    # Validate document type
    if document_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(status_code=400, detail=f"Document type must be one of: {ALLOWED_DOCUMENT_TYPES}")

    # Sprint 7 follow-up: bounded read + extension + magic-byte + filename
    # sanitization. Same rules as the tenant self-service upload.
    validated = await read_document_upload(file)
    s3_key = (
        f"tenant-documents/{tenant_id}/{uuid.uuid4()}-{validated.safe_filename}"
    )

    # Upload to S3
    try:
        file_url = upload_file(s3_key, validated.content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

    # Singleton ID types replace any previous document of the same type.
    if document_type in SINGLETON_DOCUMENT_TYPES:
        for _old in (
            db.query(TenantDocument)
            .filter(
                TenantDocument.tenant_id == tenant_id,
                TenantDocument.document_type == document_type,
            )
            .all()
        ):
            db.delete(_old)

    # Save record
    document = TenantDocument(
        id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        document_type=document_type,
        file_url=file_url,
        original_filename=validated.display_filename,
        uploaded_by_user_id=current_user.id,
    )
    db.add(document)
    db.flush()

    # Audit log
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="create",
        entity_type="tenant_document",
        entity_id=document.id,
        description=f"Uploaded {document_type} for tenant {tenant.full_name}",
        new_values={
            "filename": validated.display_filename,
            "document_type": document_type,
        },
    )

    db.commit()
    db.refresh(document)

    return {
        "id": document.id,
        "tenant_id": document.tenant_id,
        "document_type": document.document_type,
        "file_url": document.file_url,
        "original_filename": document.original_filename,
        "uploaded_at": document.uploaded_at,
    }


# ─── List Tenant Documents (owner / PM, keyed on tenant id) ───

@router.get("/{tenant_id}/documents")
def list_tenant_documents(
    tenant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    # Verify tenant belongs to this org
    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == tenant_id,
            Tenant.organization_id == membership.organization_id
        )
        .first()
    )
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if not tenant_visible(db, current_user, membership, tenant.id):
        raise HTTPException(status_code=404, detail="Tenant not found")

    documents = (
        db.query(TenantDocument)
        .filter(TenantDocument.tenant_id == tenant_id)
        .order_by(TenantDocument.uploaded_at.desc())
        .all()
    )

    return [
        {
            "id": d.id,
            "tenant_id": d.tenant_id,
            "document_type": d.document_type,
            "file_url": d.file_url,
            "original_filename": d.original_filename,
            "uploaded_at": d.uploaded_at,
        }
        for d in documents
    ]


# ─── Delete Tenant Document (owner / PM, keyed on tenant id) ───

@router.delete("/{tenant_id}/documents/{document_id}")
def delete_tenant_document(
    tenant_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    # Verify tenant belongs to this org
    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == tenant_id,
            Tenant.organization_id == membership.organization_id
        )
        .first()
    )
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    require_tenant_write(db, current_user, membership, tenant.id)

    document = (
        db.query(TenantDocument)
        .filter(
            TenantDocument.id == document_id,
            TenantDocument.tenant_id == tenant_id
        )
        .first()
    )

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Audit log
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="delete",
        entity_type="tenant_document",
        entity_id=document.id,
        description=f"Deleted {document.document_type} for tenant {tenant.full_name}",
    )

    # Note: we don't delete the actual S3 file here — that can be cleaned up
    # by a separate cleanup job if needed. Just remove the DB reference.
    db.delete(document)
    db.commit()

    return {"message": "Document deleted"}