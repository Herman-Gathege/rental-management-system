# backend/app/api/routes/units.py
#
# Dec 2026 — role scoping (services/access_scope.py):
#   - list / get: landlord sees every unit in the org; finance and property
#     managers only units in their assigned properties; tenants none (their
#     own unit comes through the tenant dashboard endpoints).
#   - create / update / delete: landlord only.
#
# Dec 2026 (Item 7): delete now refuses a unit with ANY lease history (not
# only an active lease) — deleting it would take its leases, charges and
# payments with it, or fail with a server error. Other links (tickets,
# expenses) give a clear 400 instead of a 500.
#
# Dec 2026 (Item 9): responses include status (available / blocked /
# under_repair) and is_frozen; the landlord sets them through PUT. A null
# status or freeze flag in the payload means "leave as is".
#
# Dec 2026: status_note — the reason a unit is blocked / under repair. It's
# trimmed (max 200 characters), and cleared when the unit goes back to
# Available.
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import uuid

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.models.property import Property
from app.models.unit import Unit
from app.models.lease import Lease
from app.models.tenant import Tenant
from app.schemas.rental import UnitCreate, UnitUpdate
from app.services.audit_service import log_action
from app.services.access_scope import scoped_property_ids, require_role
from app.core.roles import LANDLORD

router = APIRouter(prefix="/units", tags=["Units"])


def get_user_org(user, db):
    membership = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).first()
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    return membership


def _unit_in_scope(db, user, membership, unit) -> bool:
    allowed = scoped_property_ids(db, user, membership)
    return allowed is None or unit.property_id in allowed


def unit_response(u, db):
    active_lease = db.query(Lease).filter(Lease.unit_id == u.id, Lease.status == "active").first()
    tenant_name = None
    occupancy = "vacant"
    if active_lease:
        occupancy = "occupied"
        tenant = db.query(Tenant).filter(Tenant.id == active_lease.tenant_id).first()
        if tenant:
            tenant_name = tenant.full_name
    return {
        "id": u.id, "property_id": u.property_id,
        "property_name": u.property.name if u.property else None,
        "name": u.name, "description": u.description,
        "bedrooms": u.bedrooms, "bathrooms": u.bathrooms,
        "size_sqm": u.size_sqm, "rent_amount": float(u.rent_amount),
        "is_active": u.is_active, "created_at": u.created_at,
        "occupancy_status": occupancy, "tenant_name": tenant_name,
        # Item 9
        "status": u.status or "available",
        "is_frozen": bool(u.is_frozen),
        "status_note": u.status_note,
    }


@router.post("/")
def create_unit(payload: UnitCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org(current_user, db)
    require_role(membership, LANDLORD)
    prop = db.query(Property).filter(Property.id == payload.property_id, Property.organization_id == membership.organization_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    unit = Unit(id=str(uuid.uuid4()), property_id=payload.property_id, name=payload.name, description=payload.description, bedrooms=payload.bedrooms, bathrooms=payload.bathrooms, size_sqm=payload.size_sqm, rent_amount=payload.rent_amount)
    db.add(unit)
    db.flush()
    log_action(db, membership.organization_id, current_user.id, "create", "unit", unit.id, f"Created unit: {payload.name} in {prop.name}", new_values={"name": payload.name, "rent_amount": payload.rent_amount})
    db.commit()
    db.refresh(unit)
    return unit_response(unit, db)


@router.get("/")
def list_units(property_id: str = Query(None), current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org(current_user, db)
    query = db.query(Unit).join(Property, Unit.property_id == Property.id).filter(Property.organization_id == membership.organization_id)
    allowed = scoped_property_ids(db, current_user, membership)
    if allowed is not None:
        if not allowed:
            return []
        query = query.filter(Unit.property_id.in_(allowed))
    if property_id:
        query = query.filter(Unit.property_id == property_id)
    return [unit_response(u, db) for u in query.all()]


@router.get("/{unit_id}")
def get_unit(unit_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org(current_user, db)
    unit = db.query(Unit).join(Property, Unit.property_id == Property.id).filter(Unit.id == unit_id, Property.organization_id == membership.organization_id).first()
    if not unit or not _unit_in_scope(db, current_user, membership, unit):
        raise HTTPException(status_code=404, detail="Unit not found")
    return unit_response(unit, db)


@router.put("/{unit_id}")
def update_unit(unit_id: str, payload: UnitUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org(current_user, db)
    require_role(membership, LANDLORD)
    unit = db.query(Unit).join(Property, Unit.property_id == Property.id).filter(Unit.id == unit_id, Property.organization_id == membership.organization_id).first()
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")
    old_values = {"name": unit.name, "rent_amount": float(unit.rent_amount), "description": unit.description, "bedrooms": unit.bedrooms, "bathrooms": unit.bathrooms,
                  "status": unit.status, "is_frozen": bool(unit.is_frozen)}
    update_data = payload.dict(exclude_unset=True)
    # Item 9: null means "leave as is" (both columns are NOT NULL).
    for k in ("status", "is_frozen"):
        if k in update_data and update_data[k] is None:
            update_data.pop(k)
    if "status_note" in update_data:
        note = (update_data["status_note"] or "").strip()
        update_data["status_note"] = note[:200] or None
    # Back to Available: the block reason no longer applies.
    if update_data.get("status", unit.status) == "available":
        update_data["status_note"] = None
    old_values["status_note"] = unit.status_note
    for key, value in update_data.items():
        setattr(unit, key, value)
    log_action(db, membership.organization_id, current_user.id, "update", "unit", unit.id, f"Updated unit: {unit.name}", old_values=old_values, new_values=update_data)
    db.commit()
    db.refresh(unit)
    return unit_response(unit, db)


@router.delete("/{unit_id}")
def delete_unit(unit_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org(current_user, db)
    require_role(membership, LANDLORD)
    unit = db.query(Unit).join(Property, Unit.property_id == Property.id).filter(Unit.id == unit_id, Property.organization_id == membership.organization_id).first()
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")
    active_lease = db.query(Lease).filter(Lease.unit_id == unit_id, Lease.status == "active").first()
    if active_lease:
        raise HTTPException(status_code=400, detail="Cannot delete unit with an active lease")
    if db.query(Lease).filter(Lease.unit_id == unit_id).first():
        raise HTTPException(
            status_code=400,
            detail="This unit has lease history (past tenants and their payments), so it can't be deleted.",
        )
    name = unit.name
    log_action(db, membership.organization_id, current_user.id, "delete", "unit", unit.id, f"Deleted unit: {name}")
    db.delete(unit)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Unit {name} is still linked to other records (such as tickets or expenses), so it can't be deleted.",
        )
    db.commit()
    return {"message": "Unit deleted"}