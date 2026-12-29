# backend/app/api/routes/properties.py
#
# Bundle 3 (Dec 2026): each property carries four switches for the optional
# deposits its leases may charge (water, garbage, electricity, service
# charge). All off by default; the landlord turns them on with PUT
# /properties/{id}. Every property response includes them.
#
# Dec 2026 (Item 7): DELETE /properties/{id}, landlord only. A property that
# still has units is refused with a clear message ("delete its units first")
# rather than cascading — units carry leases, charges and payments, and
# money history must never disappear as a side effect. Manager / finance
# assignments are removed with the property. Anything else still linked
# (e.g. expenses) is refused with a 400 instead of a server error.

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import uuid
from pydantic import BaseModel
from typing import Optional

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.models.property import Property
from app.models.property_manager import PropertyManager
from app.models.property_finance_manager import PropertyFinanceManager
from app.models.unit import Unit
from app.schemas.organization import PropertyCreate, PropertyOut, AssignManagerRequest
from app.core.roles import LANDLORD, PROPERTY_MANAGER, FINANCE
from app.services.audit_service import log_action

router = APIRouter(prefix="/properties", tags=["Properties"])


class PropertyUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    # Bundle 3: optional deposit switches
    offers_water_deposit: Optional[bool] = None
    offers_garbage_deposit: Optional[bool] = None
    offers_electricity_deposit: Optional[bool] = None
    offers_service_charge_deposit: Optional[bool] = None


DEPOSIT_SWITCHES = (
    "offers_water_deposit",
    "offers_garbage_deposit",
    "offers_electricity_deposit",
    "offers_service_charge_deposit",
)


def property_dict(p):
    return {
        "id": p.id, "name": p.name, "address": p.address, "city": p.city,
        "country": p.country, "organization_id": p.organization_id,
        "created_at": p.created_at,
        **{k: bool(getattr(p, k, False)) for k in DEPOSIT_SWITCHES},
    }


def get_user_org_membership(user, db):
    membership = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).first()
    if not membership:
        raise HTTPException(status_code=403, detail="You do not belong to any organization")
    return membership


@router.post("/", response_model=PropertyOut)
def create_property(payload: PropertyCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    if membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can create properties")
    new_property = Property(id=str(uuid.uuid4()), name=payload.name, address=payload.address, city=payload.city, country=payload.country, organization_id=membership.organization_id)
    db.add(new_property)
    db.flush()
    log_action(db, membership.organization_id, current_user.id, "create", "property", new_property.id, f"Created property: {payload.name}", new_values={"name": payload.name, "address": payload.address, "city": payload.city, "country": payload.country})
    db.commit()
    db.refresh(new_property)
    return new_property


@router.get("/")
def list_properties(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    org_id = membership.organization_id
    role = membership.role.name if membership.role else None

    if role == LANDLORD:
        properties = db.query(Property).filter(Property.organization_id == org_id).all()
    elif role == FINANCE:
        # Finance only sees the properties they're assigned to (strict).
        assigned_ids = (
            db.query(PropertyFinanceManager.property_id)
            .filter(PropertyFinanceManager.user_id == current_user.id)
            .subquery()
        )
        properties = db.query(Property).filter(
            Property.organization_id == org_id, Property.id.in_(assigned_ids)
        ).all()
    else:
        # Property managers: assigned properties.
        assigned_ids = (
            db.query(PropertyManager.property_id)
            .filter(PropertyManager.user_id == current_user.id)
            .subquery()
        )
        properties = db.query(Property).filter(
            Property.organization_id == org_id, Property.id.in_(assigned_ids)
        ).all()

    return [property_dict(p) for p in properties]


@router.get("/{property_id}")
def get_property(property_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    prop = db.query(Property).filter(Property.id == property_id, Property.organization_id == membership.organization_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")

    managers = db.query(PropertyManager).filter(PropertyManager.property_id == property_id).all()
    manager_list = []
    for pm in managers:
        user = db.query(User).filter(User.id == pm.user_id).first()
        if user:
            manager_list.append({"user_id": user.id, "email": user.email})

    finance_managers = db.query(PropertyFinanceManager).filter(PropertyFinanceManager.property_id == property_id).all()
    finance_list = []
    for fm in finance_managers:
        user = db.query(User).filter(User.id == fm.user_id).first()
        if user:
            finance_list.append({"user_id": user.id, "email": user.email})

    return {**property_dict(prop), "managers": manager_list, "finance_managers": finance_list}


@router.put("/{property_id}")
def update_property(property_id: str, payload: PropertyUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    if membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can edit properties")
    prop = db.query(Property).filter(Property.id == property_id, Property.organization_id == membership.organization_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    old_values = {"name": prop.name, "address": prop.address, "city": prop.city, "country": prop.country,
                  **{k: bool(getattr(prop, k, False)) for k in DEPOSIT_SWITCHES}}
    update_data = payload.dict(exclude_unset=True)
    # A switch sent as null means "leave as is", not "off".
    for k in DEPOSIT_SWITCHES:
        if k in update_data and update_data[k] is None:
            update_data.pop(k)
    for key, value in update_data.items():
        setattr(prop, key, value)
    log_action(db, membership.organization_id, current_user.id, "update", "property", prop.id, f"Updated property: {prop.name}", old_values=old_values, new_values=update_data)
    db.commit()
    db.refresh(prop)
    return property_dict(prop)


@router.delete("/{property_id}")
def delete_property(property_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    if not membership.role or membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can delete properties")
    prop = db.query(Property).filter(Property.id == property_id, Property.organization_id == membership.organization_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")

    unit_count = db.query(Unit).filter(Unit.property_id == property_id).count()
    if unit_count:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{prop.name} still has {unit_count} unit{'s' if unit_count != 1 else ''}. "
                "Delete its units first, then delete the property."
            ),
        )

    name = prop.name
    # Assignments are just links — they go with the property.
    db.query(PropertyManager).filter(PropertyManager.property_id == property_id).delete(synchronize_session=False)
    db.query(PropertyFinanceManager).filter(PropertyFinanceManager.property_id == property_id).delete(synchronize_session=False)
    log_action(db, membership.organization_id, current_user.id, "delete", "property", prop.id, f"Deleted property: {name}")
    db.delete(prop)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"{name} is still linked to other records (such as expenses), so it can't be deleted.",
        )
    db.commit()
    return {"message": f"Property {name} deleted"}


@router.post("/{property_id}/assign-manager")
def assign_manager(property_id: str, payload: AssignManagerRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    if membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can assign managers")
    prop = db.query(Property).filter(Property.id == property_id, Property.organization_id == membership.organization_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    target_membership = db.query(OrganizationMember).filter(OrganizationMember.user_id == payload.user_id, OrganizationMember.organization_id == membership.organization_id).first()
    if not target_membership:
        raise HTTPException(status_code=404, detail="User is not a member of this organization")
    if target_membership.role.name != PROPERTY_MANAGER:
        raise HTTPException(status_code=400, detail="User must have the PROPERTY_MANAGER role")
    existing = db.query(PropertyManager).filter(PropertyManager.property_id == property_id, PropertyManager.user_id == payload.user_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Manager is already assigned")
    assignment = PropertyManager(id=str(uuid.uuid4()), property_id=property_id, user_id=payload.user_id)
    db.add(assignment)
    user = db.query(User).filter(User.id == payload.user_id).first()
    log_action(db, membership.organization_id, current_user.id, "create", "property_manager", assignment.id, f"Assigned {user.email} to {prop.name}")
    db.commit()
    return {"message": f"Manager {user.email} assigned to {prop.name}", "property_id": property_id, "user_id": payload.user_id}


@router.delete("/{property_id}/remove-manager/{user_id}")
def remove_manager(property_id: str, user_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    if membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can remove managers")
    assignment = db.query(PropertyManager).filter(PropertyManager.property_id == property_id, PropertyManager.user_id == user_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    log_action(db, membership.organization_id, current_user.id, "delete", "property_manager", assignment.id, f"Removed manager from property {property_id}")
    db.delete(assignment)
    db.commit()
    return {"message": "Manager removed from property"}


# ─── Finance manager assignment (mirror of property-manager assignment) ───
@router.post("/{property_id}/assign-finance")
def assign_finance(property_id: str, payload: AssignManagerRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    if membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can assign finance managers")
    prop = db.query(Property).filter(Property.id == property_id, Property.organization_id == membership.organization_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    target_membership = db.query(OrganizationMember).filter(OrganizationMember.user_id == payload.user_id, OrganizationMember.organization_id == membership.organization_id).first()
    if not target_membership:
        raise HTTPException(status_code=404, detail="User is not a member of this organization")
    if target_membership.role.name != FINANCE:
        raise HTTPException(status_code=400, detail="User must have the FINANCE role")
    existing = db.query(PropertyFinanceManager).filter(PropertyFinanceManager.property_id == property_id, PropertyFinanceManager.user_id == payload.user_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Finance manager is already assigned")
    assignment = PropertyFinanceManager(id=str(uuid.uuid4()), property_id=property_id, user_id=payload.user_id)
    db.add(assignment)
    user = db.query(User).filter(User.id == payload.user_id).first()
    log_action(db, membership.organization_id, current_user.id, "create", "property_finance_manager", assignment.id, f"Assigned finance manager {user.email} to {prop.name}")
    db.commit()
    return {"message": f"Finance manager {user.email} assigned to {prop.name}", "property_id": property_id, "user_id": payload.user_id}


@router.delete("/{property_id}/remove-finance/{user_id}")
def remove_finance(property_id: str, user_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org_membership(current_user, db)
    if membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can remove finance managers")
    assignment = db.query(PropertyFinanceManager).filter(PropertyFinanceManager.property_id == property_id, PropertyFinanceManager.user_id == user_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    log_action(db, membership.organization_id, current_user.id, "delete", "property_finance_manager", assignment.id, f"Removed finance manager from property {property_id}")
    db.delete(assignment)
    db.commit()
    return {"message": "Finance manager removed from property"}
