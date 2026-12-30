# backend/app/api/routes/leases.py
#
# Bundle 2 (Dec 2026) — transfer a tenant between units:
#   - POST /leases/{lease_id}/transfer  (Landlord + Property Manager only)
#   - GET  /leases/?unit_id=...         (lease history for one unit)
#   - enrich_lease adds property_id, transferred_from_lease_id and
#     transferred_to_lease_id, and works out deposit_outstanding across the
#     tenancy chain (the deposit charge may sit on an earlier lease).
#
# Bundle 3 (Dec 2026) — optional per-type deposits:
#   - create: base deposit is required (0 allowed); optional water / garbage /
#     electricity / service-charge deposits each get their own deposit charge
#   - update: optional deposits can be changed or cleared (see deposit_service)
#   - enrich_lease returns the optional deposit fields and the property's
#     deposit switches, so the edit form knows what to offer
#
# Dec 2026 — role scoping (services/access_scope.py):
#   - list / get: landlord sees the whole org; finance and property managers
#     only leases in their assigned properties; a tenant only their own.
#   - create / update / move-in / signed documents: landlord, or a property
#     manager on an assigned property. Move-out and terminate: landlord only.
#
# Dec 2026 — blocked units: a unit that's Blocked or Under repair can't take a
# new lease (create) or a transferred tenant (transfer target). 400 with the
# reason, from services/unit_availability.py.
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session
import uuid
from datetime import date
from typing import Optional

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.models.property import Property
from app.models.unit import Unit
from app.models.tenant import Tenant
from app.models.lease import Lease
from app.models.charge import Charge
from app.models.lease_inspection import LeaseInspection
from app.schemas.rental import LeaseCreate, LeaseUpdate
from app.services.audit_service import log_action
from app.services.inspection_service import create_inspection_for_lease
from app.services.billing_service import recompute_lease_settlement, deposit_remaining
from app.services.lease_transfer_service import transfer_lease, TransferError
from app.services.unit_availability import unit_block_reason
from app.services.deposit_service import (
    DepositError,
    OPTIONAL_INPUT_FIELDS,
    validate_base_deposit,
    create_lease_deposit_charges,
    update_lease_optional_deposits,
    lease_deposit_fields,
    property_deposit_settings,
)
from app.services.expense_service import get_pm_property_ids
from app.services.access_scope import (
    lease_visible,
    visible_lease_ids,
    require_role,
    require_lease_write,
    require_unit_in_scope,
)
from app.core.roles import LANDLORD, PROPERTY_MANAGER
from app.services.messaging import notify_lease_created
from app.services.s3_service import upload_file

router = APIRouter(prefix="/leases", tags=["Leases"])

# Roles allowed to transfer a tenant between units (Bundle 2 decision).
TRANSFER_ROLES = {LANDLORD, PROPERTY_MANAGER}


class LeaseTransferRequest(BaseModel):
    target_unit_id: str
    rent_amount: float
    # Defaults to today. Can be in the past (not before the lease started),
    # never in the future.
    effective_date: Optional[date] = None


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


def enrich_lease(lease, db):
    """Add tenant_name, unit_name, property_name + inspection summary to lease response."""
    tenant = db.query(Tenant).filter(Tenant.id == lease.tenant_id).first()
    unit = db.query(Unit).filter(Unit.id == lease.unit_id).first()
    prop = db.query(Property).filter(Property.id == unit.property_id).first() if unit else None

    # Summarize inspections for this lease
    inspections = (
        db.query(LeaseInspection)
        .filter(LeaseInspection.lease_id == lease.id)
        .all()
    )

    move_in_inspection = next((i for i in inspections if i.inspection_type == "move_in"), None)
    move_out_inspection = next((i for i in inspections if i.inspection_type == "move_out"), None)

    # ─── Sprint 7 polish: deposit_outstanding ───
    # Lets the record-payment form default sensibly: if this lease's deposit
    # charge is still unpaid, the form pre-selects "Deposit" and prefills the
    # deposit amount. Once the deposit is paid, the same form defaults to
    # "Rent" for subsequent monthly payments. True iff a deposit-type charge
    # exists for this lease and its status is not "paid".
    #
    # Bundle 2: worked out across the tenancy chain. After a transfer the
    # deposit charge stays on the first lease, so looking only at this lease
    # would wrongly say "no deposit owed".
    deposit_outstanding = deposit_remaining(db, lease.id) > 0

    # Bundle 2: links to the lease this one replaced / was replaced by.
    successor = (
        db.query(Lease.id)
        .filter(Lease.transferred_from_lease_id == lease.id)
        .first()
    )

    return {
        "id": lease.id,
        "organization_id": lease.organization_id,
        "unit_id": lease.unit_id,
        "tenant_id": lease.tenant_id,
        "start_date": lease.start_date,
        "end_date": lease.end_date,
        "move_in_date": lease.move_in_date,
        "rent_amount": float(lease.rent_amount),
        "deposit_amount": float(lease.deposit_amount) if lease.deposit_amount else 0,
        "deposit_outstanding": deposit_outstanding,
        "billing_day": lease.billing_day,
        "signed_on_behalf_of": lease.signed_on_behalf_of,
        # "signed_lease_url": lease.signed_lease_url,
        "signed_lease_urls": lease.signed_lease_urls or [],
        "status": lease.status,
        "created_at": lease.created_at,
        "tenant_name": tenant.full_name if tenant else None,
        "unit_name": unit.name if unit else None,
        "property_name": prop.name if prop else None,
        "property_id": prop.id if prop else None,
        "transferred_from_lease_id": lease.transferred_from_lease_id,
        "transferred_to_lease_id": successor.id if successor else None,
        "move_in_inspection": {
            "id": move_in_inspection.id,
            "status": move_in_inspection.status,
            "inspection_date": move_in_inspection.inspection_date,
        } if move_in_inspection else None,
        "move_out_inspection": {
            "id": move_out_inspection.id,
            "status": move_out_inspection.status,
            "inspection_date": move_out_inspection.inspection_date,
        } if move_out_inspection else None,
        "custom_fields": lease.custom_fields or [],
        # Bundle 3: optional deposits on this lease + what the property offers.
        **lease_deposit_fields(lease),
        "deposit_settings": property_deposit_settings(prop) if prop else {},
        # D14.3: utility billing fields.
        "water_per_unit_rate": float(lease.water_per_unit_rate) if lease.water_per_unit_rate is not None else None,
        "water_previous_reading": float(lease.water_previous_reading) if lease.water_previous_reading is not None else None,
        "water_current_reading": float(lease.water_current_reading) if lease.water_current_reading is not None else None,
        "water_last_read_at": lease.water_last_read_at,
        "garbage_monthly": float(lease.garbage_monthly) if lease.garbage_monthly is not None else None,
        "electricity_monthly": float(lease.electricity_monthly) if lease.electricity_monthly is not None else None,
        "service_charge_monthly": float(lease.service_charge_monthly) if lease.service_charge_monthly is not None else None,
    }


# ─── Create Lease ───

@router.post("/")
def create_lease(
    payload: LeaseCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    membership = get_user_org(current_user, db)
    org_id = membership.organization_id

    # Dec 2026 role scoping: landlord or property manager only.
    require_role(membership, LANDLORD, PROPERTY_MANAGER)

    # Verify unit belongs to this org
    unit = (
        db.query(Unit)
        .join(Property, Unit.property_id == Property.id)
        .filter(
            Unit.id == payload.unit_id,
            Property.organization_id == org_id
        )
        .first()
    )
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")
    require_unit_in_scope(db, current_user, membership, unit)

    # Dec 2026: no tenant on a blocked / under-repair unit.
    blocked = unit_block_reason(unit)
    if blocked:
        raise HTTPException(status_code=400, detail=blocked)

    # Verify tenant belongs to this org
    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.id == payload.tenant_id,
            Tenant.organization_id == org_id
        )
        .first()
    )
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    # Check unit doesn't already have an active lease
    existing = (
        db.query(Lease)
        .filter(Lease.unit_id == payload.unit_id, Lease.status == "active")
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Unit already has an active lease")

    prop = db.query(Property).filter(Property.id == unit.property_id).first()

    # Bundle 3: base deposit is required (0 allowed). Checked before anything
    # is written so a bad value never leaves a half-made lease.
    try:
        base_deposit = validate_base_deposit(payload.deposit_amount)
    except DepositError as e:
        raise HTTPException(status_code=400, detail=e.message)

    # Create the lease
    lease = Lease(
        id=str(uuid.uuid4()),
        organization_id=org_id,
        unit_id=payload.unit_id,
        tenant_id=payload.tenant_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        move_in_date=payload.move_in_date or payload.start_date,
        rent_amount=payload.rent_amount,
        deposit_amount=base_deposit,
        billing_day=payload.billing_day or 1,
        signed_on_behalf_of=payload.signed_on_behalf_of,
        status="active",
        custom_fields=payload.custom_fields or [],
        # D14.3: utility billing fields (blank = not charged).
        water_per_unit_rate=payload.water_per_unit_rate,
        water_previous_reading=payload.water_previous_reading,
        water_current_reading=payload.water_current_reading,
        water_last_read_at=payload.water_last_read_at,
        garbage_monthly=payload.garbage_monthly,
        electricity_monthly=payload.electricity_monthly,
        service_charge_monthly=payload.service_charge_monthly,
    )
    db.add(lease)
    db.flush()

    # ─── Deposit charges ───
    # Sprint 6.2 (#7): one base deposit charge when the base deposit is above
    # zero, kept separate from rent so dashboards never count deposit money as
    # rent collected.
    # Bundle 3: plus one charge per filled optional deposit (water, garbage,
    # electricity, service charge). Blank optional fields create nothing.
    optional_values = payload.dict(include=set(OPTIONAL_INPUT_FIELDS), exclude_unset=True)
    try:
        created_deposits = create_lease_deposit_charges(
            db,
            lease=lease,
            prop=prop,
            org_id=org_id,
            base_amount=base_deposit,
            optional_values=optional_values,
        )
    except DepositError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=e.message)
    if created_deposits:
        recompute_lease_settlement(db, lease.id)

    # Auto-create draft move-in inspection
    inspection = create_inspection_for_lease(
        db=db,
        lease_id=lease.id,
        organization_id=org_id,
        inspection_type="move_in",
        inspector_user_id=current_user.id,
    )

    # Audit log
    log_action(
        db=db,
        organization_id=org_id,
        user_id=current_user.id,
        action="create",
        entity_type="lease",
        entity_id=lease.id,
        description=f"Created lease: {tenant.full_name} → {unit.name}",
        new_values={
            "tenant": tenant.full_name,
            "unit": unit.name,
            "rent_amount": payload.rent_amount,
            "deposit_amount": float(base_deposit),
            "optional_deposits": {k: v for k, v in created_deposits.items() if k != "base"},
            "start_date": str(payload.start_date),
            "auto_created_inspection_id": inspection.id,
        },
    )

    db.commit()
    db.refresh(lease)

    # Fire-and-forget WhatsApp to the tenant. Runs after the response
    # is sent so it never blocks the API. Failures are logged inside
    # the notification helper.
    background_tasks.add_task(notify_lease_created, lease.id)

    return enrich_lease(lease, db)


# ─── List Leases ───

@router.get("/")
def list_leases(
    status: str = Query(None, description="Filter by status: active, ended, terminated"),
    property_id: str = Query(None, description="Filter by property"),
    unit_id: str = Query(None, description="Filter by unit (lease history for one unit)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    query = db.query(Lease).filter(
        Lease.organization_id == membership.organization_id
    )

    # Dec 2026 role scoping.
    allowed = visible_lease_ids(db, current_user, membership)
    if allowed is not None:
        if not allowed:
            return []
        query = query.filter(Lease.id.in_(allowed))

    if status:
        query = query.filter(Lease.status == status)

    if unit_id:
        query = query.filter(Lease.unit_id == unit_id)

    if property_id:
        unit_ids = (
            db.query(Unit.id)
            .filter(Unit.property_id == property_id)
            .subquery()
        )
        query = query.filter(Lease.unit_id.in_(unit_ids))

    leases = query.order_by(Lease.created_at.desc()).all()

    return [enrich_lease(l, db) for l in leases]


# ─── Get Lease ───

@router.get("/{lease_id}")
def get_lease(
    lease_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    lease = (
        db.query(Lease)
        .filter(
            Lease.id == lease_id,
            Lease.organization_id == membership.organization_id
        )
        .first()
    )

    if not lease:
        raise HTTPException(status_code=404, detail="Lease not found")

    # Dec 2026 role scoping: outside your scope reads as "not found".
    if not lease_visible(db, current_user, membership, lease.id):
        raise HTTPException(status_code=404, detail="Lease not found")

    return enrich_lease(lease, db)


# ─── Update Lease ───

@router.put("/{lease_id}")
def update_lease(
    lease_id: str,
    payload: LeaseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)

    lease = (
        db.query(Lease)
        .filter(
            Lease.id == lease_id,
            Lease.organization_id == membership.organization_id
        )
        .first()
    )

    if not lease:
        raise HTTPException(status_code=404, detail="Lease not found")

    # Dec 2026 role scoping: landlord, or a property manager on an assigned property.
    require_lease_write(db, current_user, membership, lease)

    if lease.status != "active":
        raise HTTPException(status_code=400, detail="Can only update active leases")

    old_values = {
        "rent_amount": float(lease.rent_amount),
        "end_date": str(lease.end_date),
        "billing_day": lease.billing_day,
        "move_in_date": str(lease.move_in_date) if lease.move_in_date else None,
        "signed_on_behalf_of": lease.signed_on_behalf_of,
    }

    update_data = payload.dict(exclude_unset=True)

    # Bundle 3: optional deposits go through deposit_service (charges, paid
    # checks); everything else is set on the lease as before.
    deposit_values = {k: update_data.pop(k) for k in list(update_data) if k in OPTIONAL_INPUT_FIELDS}

    for key, value in update_data.items():
        setattr(lease, key, value)

    deposit_old, deposit_new = {}, {}
    if deposit_values:
        unit = db.query(Unit).filter(Unit.id == lease.unit_id).first()
        prop = db.query(Property).filter(Property.id == unit.property_id).first() if unit else None
        try:
            deposit_old, deposit_new = update_lease_optional_deposits(
                db,
                lease=lease,
                prop=prop,
                org_id=membership.organization_id,
                values=deposit_values,
            )
        except DepositError as e:
            db.rollback()
            raise HTTPException(status_code=400, detail=e.message)
        if deposit_new or deposit_old:
            recompute_lease_settlement(db, lease.id)
            old_values.update(deposit_old)

    if not update_data and not deposit_new and not deposit_old:
        return enrich_lease(lease, db)

    changed = {k: str(v) for k, v in update_data.items()}
    changed.update(deposit_new)
    description = f"Updated lease {lease.id}"
    if deposit_new or deposit_old:
        description = f"Updated lease {lease.id} (deposits changed)"

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="update",
        entity_type="lease",
        entity_id=lease.id,
        description=description,
        old_values=old_values,
        new_values=changed,
    )

    db.commit()
    db.refresh(lease)

    return enrich_lease(lease, db)


# ─── Transfer to another unit (Bundle 2) ───
#
# Moves the tenant to a vacant unit in the same property without ending the
# tenancy. All-or-nothing: the service stages everything in this session and
# we commit once; any error rolls the whole transfer back. No WhatsApp is sent.

@router.post("/{lease_id}/transfer")
def transfer_lease_route(
    lease_id: str,
    payload: LeaseTransferRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)
    org_id = membership.organization_id
    role = membership.role.name if membership.role else None

    if role not in TRANSFER_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only a landlord or property manager can transfer a tenant.",
        )

    # A property manager may only transfer within properties assigned to them.
    if role == PROPERTY_MANAGER:
        lease_property_id = (
            db.query(Unit.property_id)
            .join(Lease, Lease.unit_id == Unit.id)
            .filter(Lease.id == lease_id, Lease.organization_id == org_id)
            .scalar()
        )
        allowed = get_pm_property_ids(db, current_user.id, org_id) or []
        if lease_property_id not in allowed:
            raise HTTPException(
                status_code=403,
                detail="You can only transfer tenants in properties assigned to you.",
            )

    # Dec 2026: the new unit can't be blocked / under repair. (A missing
    # target unit is left to the transfer service, which reports it.)
    target_unit = (
        db.query(Unit)
        .join(Property, Unit.property_id == Property.id)
        .filter(Unit.id == payload.target_unit_id, Property.organization_id == org_id)
        .first()
    )
    blocked = unit_block_reason(target_unit)
    if blocked:
        raise HTTPException(status_code=400, detail=blocked)

    try:
        result = transfer_lease(
            db,
            organization_id=org_id,
            user_id=current_user.id,
            lease_id=lease_id,
            target_unit_id=payload.target_unit_id,
            rent_amount=payload.rent_amount,
            effective_date=payload.effective_date or date.today(),
        )
        db.commit()
    except TransferError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.message)
    except Exception:
        db.rollback()
        raise

    new_lease = result["new_lease"]
    db.refresh(new_lease)

    return {
        "message": (
            f"{result['tenant'].full_name} moved from unit {result['old_unit'].name} "
            f"to unit {result['new_unit'].name}"
        ),
        "old_lease_id": result["old_lease"].id,
        "new_unit_id": result["new_unit"].id,
        "rent_balance": result["rent_balance"],
        "deposit_outstanding": result["deposit_outstanding"],
        "lease": enrich_lease(new_lease, db),
    }


# ─── Initiate Move-In ───
#
# Normally, a draft move-in inspection is auto-created when a lease is
# created (see create_lease above). This endpoint is a recovery path
# for leases whose auto-created move-in inspection is missing — either
# because it was deleted, or because the auto-create step ran while
# the org had no checklist template items yet (producing an empty
# inspection that had to be discarded). Idempotent: if a move-in
# inspection already exists for the lease, return it instead of
# creating a duplicate.

@router.post("/{lease_id}/initiate-move-in")
def initiate_move_in(
    lease_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Start (or resume) a draft move-in inspection for a lease.

    Idempotent — if a move-in inspection already exists (draft or signed),
    it is returned as-is; no duplicate is created.
    """
    membership = get_user_org(current_user, db)

    lease = (
        db.query(Lease)
        .filter(
            Lease.id == lease_id,
            Lease.organization_id == membership.organization_id
        )
        .first()
    )

    if not lease:
        raise HTTPException(status_code=404, detail="Lease not found")

    # Dec 2026 role scoping: landlord, or a property manager on an assigned property.
    require_lease_write(db, current_user, membership, lease)

    # If a move-in inspection already exists, return it (idempotent)
    existing_move_in = (
        db.query(LeaseInspection)
        .filter(
            LeaseInspection.lease_id == lease_id,
            LeaseInspection.inspection_type == "move_in"
        )
        .first()
    )

    if existing_move_in:
        return {
            "message": "Move-in inspection already exists",
            "inspection_id": existing_move_in.id,
            "status": existing_move_in.status,
        }

    # Create the move-in inspection (seeded with checklist items)
    inspection = create_inspection_for_lease(
        db=db,
        lease_id=lease_id,
        organization_id=membership.organization_id,
        inspection_type="move_in",
        inspector_user_id=current_user.id,
    )

    # Audit log
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="create",
        entity_type="inspection",
        entity_id=inspection.id,
        description=f"Initiated move-in inspection for lease {lease_id}",
    )

    db.commit()
    db.refresh(inspection)

    return {
        "message": "Move-in inspection created. Conduct and sign it with the tenant.",
        "inspection_id": inspection.id,
        "status": inspection.status,
    }


# ─── Initiate Move-Out ───
#
# This is the new entry point that replaces direct termination.
# It creates a draft move-out inspection that must be completed
# and signed before the lease can be terminated.

@router.post("/{lease_id}/initiate-move-out")
def initiate_move_out(
    lease_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Start the move-out process by creating a draft move-out inspection.

    The lease remains 'active' until the move-out inspection is signed.
    Returns the inspection so the frontend can redirect to it.

    If a draft move-out inspection already exists, returns that one
    (idempotent — safe to call twice).
    """
    membership = get_user_org(current_user, db)

    lease = (
        db.query(Lease)
        .filter(
            Lease.id == lease_id,
            Lease.organization_id == membership.organization_id
        )
        .first()
    )

    if not lease:
        raise HTTPException(status_code=404, detail="Lease not found")

    # Dec 2026 role scoping: move-out is landlord-only (matches the UI).
    require_lease_write(db, current_user, membership, lease, roles=(LANDLORD,))

    if lease.status != "active":
        raise HTTPException(status_code=400, detail="Lease is not active")

    # If a move-out inspection already exists, return it
    existing_move_out = (
        db.query(LeaseInspection)
        .filter(
            LeaseInspection.lease_id == lease_id,
            LeaseInspection.inspection_type == "move_out"
        )
        .first()
    )

    if existing_move_out:
        return {
            "message": "Move-out inspection already exists",
            "inspection_id": existing_move_out.id,
            "status": existing_move_out.status,
        }

    # Create the move-out inspection (seeded with checklist items)
    inspection = create_inspection_for_lease(
        db=db,
        lease_id=lease_id,
        organization_id=membership.organization_id,
        inspection_type="move_out",
        inspector_user_id=current_user.id,
    )

    # Audit log
    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="create",
        entity_type="inspection",
        entity_id=inspection.id,
        description=f"Initiated move-out inspection for lease {lease_id}",
    )

    db.commit()
    db.refresh(inspection)

    return {
        "message": "Move-out inspection created. Conduct and sign it to complete termination.",
        "inspection_id": inspection.id,
        "status": inspection.status,
    }


# ─── Terminate Lease ───
#
# This now requires a SIGNED move-out inspection.
# If you want to terminate, call initiate-move-out first,
# fill out the inspection, and sign it. The sign endpoint
# will automatically terminate the lease.
#
# This endpoint remains as a safety check / direct call only
# fires when the move-out is already signed.

@router.post("/{lease_id}/terminate")
def terminate_lease(
    lease_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark a lease as terminated.

    Guard: requires a SIGNED move-out inspection to exist.
    Returns 400 if no signed move-out inspection is found.
    """
    membership = get_user_org(current_user, db)

    lease = (
        db.query(Lease)
        .filter(
            Lease.id == lease_id,
            Lease.organization_id == membership.organization_id
        )
        .first()
    )

    if not lease:
        raise HTTPException(status_code=404, detail="Lease not found")

    # Dec 2026 role scoping: termination is landlord-only (matches the UI).
    require_lease_write(db, current_user, membership, lease, roles=(LANDLORD,))

    if lease.status != "active":
        raise HTTPException(status_code=400, detail="Lease is not active")

    # Termination guard: require a signed move-out inspection
    signed_move_out = (
        db.query(LeaseInspection)
        .filter(
            LeaseInspection.lease_id == lease_id,
            LeaseInspection.inspection_type == "move_out",
            LeaseInspection.status == "signed"
        )
        .first()
    )

    if not signed_move_out:
        raise HTTPException(
            status_code=400,
            detail="A signed move-out inspection is required before terminating this lease. "
                   "Initiate move-out and complete the inspection first."
        )

    lease.status = "terminated"

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="terminate",
        entity_type="lease",
        entity_id=lease.id,
        description=f"Terminated lease {lease.id}",
        old_values={"status": "active"},
        new_values={"status": "terminated"},
    )

    db.commit()

    return {
        "message": "Lease terminated",
        "lease_id": lease.id,
        "status": lease.status,
    }


# ─── Upload Signed Lease Document ───

@router.post("/{lease_id}/signed-document")
async def upload_signed_lease(
    lease_id: str,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Upload up to 3 signed lease documents."""
    
    membership = get_user_org(current_user, db)

    lease = (
        db.query(Lease)
        .filter(
            Lease.id == lease_id,
            Lease.organization_id == membership.organization_id
        )
        .first()
    )

    if not lease:
        raise HTTPException(status_code=404, detail="Lease not found")

    # Dec 2026 role scoping: landlord, or a property manager on an assigned property.
    require_lease_write(db, current_user, membership, lease)

    if len(files) > 3:
        raise HTTPException(
            status_code=400,
            detail="Maximum 3 files allowed"
        )

    uploaded_urls = lease.signed_lease_urls or []

    remaining_slots = 3 - len(uploaded_urls)

    if len(files) > remaining_slots:
        raise HTTPException(
            status_code=400,
            detail=f"You can only upload {remaining_slots} more file(s)"
        )

    try:
        for file in files:
            file_bytes = await file.read()

            s3_key = (
                f"signed-leases/{lease_id}/"
                f"{uuid.uuid4()}-{file.filename}"
            )

            file_url = upload_file(s3_key, file_bytes)

            uploaded_urls.append(file_url)

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Upload failed: {str(e)}"
        )

    lease.signed_lease_urls = uploaded_urls

    log_action(
        db=db,
        organization_id=membership.organization_id,
        user_id=current_user.id,
        action="update",
        entity_type="lease",
        entity_id=lease.id,
        description=f"Uploaded signed lease documents for lease {lease.id}",
        new_values={"signed_lease_urls": uploaded_urls},
    )

    db.commit()
    db.refresh(lease)

    return {
        "message": "Signed lease documents uploaded",
        "lease_id": lease.id,
        "signed_lease_urls": uploaded_urls,
    }
