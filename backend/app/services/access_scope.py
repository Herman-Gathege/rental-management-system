# backend/app/services/access_scope.py
"""
Role-based record scoping (Dec 2026).

One place that answers "which leases / tenants may this user see or change?"
so the leases, tenants and payments routers all apply the same SaaS rules:

  LANDLORD          everything in their organization
  FINANCE           only leases in properties assigned to them
                    (property_finance_managers)
  PROPERTY_MANAGER  only leases in properties assigned to them
                    (property_managers)
  TENANT            only their own leases (tenants.user_id = their login)
  anything else     nothing

Organization scoping still happens in each query (organization_id ==
membership.organization_id); this module narrows WITHIN the organization.

Reads that fall outside the scope answer 404, not 403, so a user can't probe
which records exist. Writes by a role that may never write answer 403.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.roles import LANDLORD, PROPERTY_MANAGER, FINANCE, TENANT
from app.models.lease import Lease
from app.models.tenant import Tenant
from app.models.unit import Unit
from app.services.finance_scope import assigned_finance_property_ids, lease_ids_for_properties
from app.services.expense_service import get_pm_property_ids


def role_of(membership) -> str:
    return membership.role.name if membership.role else None


def scoped_property_ids(db: Session, user, membership):
    """None = every property in the org (landlord). A list = only these.
    Tenants and unknown roles get [] here; tenant access is per lease."""
    role = role_of(membership)
    org_id = membership.organization_id
    if role == LANDLORD:
        return None
    if role == FINANCE:
        return list(assigned_finance_property_ids(db, user.id, org_id) or [])
    if role == PROPERTY_MANAGER:
        return list(get_pm_property_ids(db, user.id, org_id) or [])
    return []


def _own_tenant_ids(db: Session, user, membership) -> list:
    return [
        tid for (tid,) in db.query(Tenant.id).filter(
            Tenant.user_id == user.id,
            Tenant.organization_id == membership.organization_id,
        ).all()
    ]


def visible_lease_ids(db: Session, user, membership):
    """None = no restriction within the org. Otherwise the lease ids allowed."""
    role = role_of(membership)
    if role == LANDLORD:
        return None
    if role in (FINANCE, PROPERTY_MANAGER):
        props = scoped_property_ids(db, user, membership)
        return list(lease_ids_for_properties(db, props) or []) if props else []
    if role == TENANT:
        tenant_ids = _own_tenant_ids(db, user, membership)
        if not tenant_ids:
            return []
        return [
            lid for (lid,) in db.query(Lease.id).filter(
                Lease.tenant_id.in_(tenant_ids),
                Lease.organization_id == membership.organization_id,
            ).all()
        ]
    return []


def visible_tenant_ids(db: Session, user, membership):
    """None = no restriction within the org. Otherwise the tenant ids allowed:
    tenants holding a lease (any status) the user can see; a tenant user sees
    only their own record."""
    role = role_of(membership)
    if role == LANDLORD:
        return None
    if role == TENANT:
        return _own_tenant_ids(db, user, membership)
    lease_ids = visible_lease_ids(db, user, membership)
    if not lease_ids:
        return []
    return list({
        tid for (tid,) in db.query(Lease.tenant_id).filter(Lease.id.in_(lease_ids)).all()
    })


def lease_visible(db: Session, user, membership, lease_id: str) -> bool:
    allowed = visible_lease_ids(db, user, membership)
    return allowed is None or lease_id in allowed


def tenant_visible(db: Session, user, membership, tenant_id: str) -> bool:
    allowed = visible_tenant_ids(db, user, membership)
    return allowed is None or tenant_id in allowed


def require_role(membership, *roles: str) -> None:
    if role_of(membership) not in roles:
        raise HTTPException(status_code=403, detail="You don't have permission to do this.")


def require_lease_write(db: Session, user, membership, lease, *, roles=(LANDLORD, PROPERTY_MANAGER)) -> None:
    """Allow a change to `lease` only for the given roles; a property manager
    only within their assigned properties."""
    require_role(membership, *roles)
    if role_of(membership) == PROPERTY_MANAGER:
        prop_id = db.query(Unit.property_id).filter(Unit.id == lease.unit_id).scalar()
        if prop_id not in (scoped_property_ids(db, user, membership) or []):
            raise HTTPException(status_code=404, detail="Lease not found")


def require_unit_in_scope(db: Session, user, membership, unit) -> None:
    """For creating a lease: a property manager may only use units in their
    assigned properties."""
    if role_of(membership) == PROPERTY_MANAGER:
        if unit.property_id not in (scoped_property_ids(db, user, membership) or []):
            raise HTTPException(status_code=404, detail="Unit not found")


def require_tenant_write(db: Session, user, membership, tenant_id: str, *, roles=(LANDLORD, PROPERTY_MANAGER)) -> None:
    require_role(membership, *roles)
    if role_of(membership) != LANDLORD and not tenant_visible(db, user, membership, tenant_id):
        raise HTTPException(status_code=404, detail="Tenant not found")
