# backend/app/api/routes/dashboard.py
"""
Role-based dashboard endpoints (Sprint 4.5).

Each role gets its own slice of data:
  - PROPERTY_MANAGER   -> /dashboard/manager/*   (their assigned properties)
  - LANDLORD           -> /dashboard/owner/*     (org-wide portfolio + money)
  - FINANCE / LANDLORD -> /dashboard/finance/*   (LANDLORD org-wide; FINANCE
                                                  scoped to assigned properties)
  - TENANT             -> /dashboard/tenant/*    (their own records)

Authz lives here; the queries live in dashboard_service. We resolve the
caller's organization + role from their OrganizationMember row -- the same
authoritative, org-scoped role source organizations.py uses -- and reject
anyone whose role isn't allowed for the endpoint.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.core.roles import LANDLORD, PROPERTY_MANAGER, FINANCE, TENANT
from app.schemas.dashboard import (
    ManagerSummaryResponse,
    FinanceSummaryResponse,
    TenantDashboardResponse,
)
from app.services import dashboard_service
from app.services.finance_scope import assigned_finance_property_ids

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _membership(db: Session, user: User) -> OrganizationMember:
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    return membership


def _require(membership: OrganizationMember, *allowed_roles: str) -> None:
    role = membership.role.name if membership.role else None
    if role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Access denied")


def _finance_scope(db: Session, user: User, membership: OrganizationMember):
    """For a FINANCE caller, the property IDs they're assigned to (strict:
    [] => sees nothing). For a LANDLORD caller, None => org-wide."""
    role = membership.role.name if membership.role else None
    if role == FINANCE:
        return assigned_finance_property_ids(db, user.id, membership.organization_id)
    return None


def _narrow(scope, property_id):
    """Apply a single-property selection on top of the role scope.
    `scope` is None (landlord = all org) or a list (finance = assigned).
    A property_id outside the scope is ignored (keeps the role scope)."""
    if not property_id:
        return scope
    if scope is None:
        return [property_id]          # landlord narrowing to one property
    if property_id in scope:
        return [property_id]          # finance narrowing to one assigned property
    return scope


# ─── Property Manager ───

@router.get("/manager/summary", response_model=ManagerSummaryResponse)
def manager_summary(
    property_id: str = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, PROPERTY_MANAGER)
    return dashboard_service.get_manager_summary(
        db, current_user.id, membership.organization_id, property_id
    )


@router.get("/manager/properties")
def manager_properties(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, PROPERTY_MANAGER)
    return dashboard_service.get_manager_properties(
        db, current_user.id, membership.organization_id
    )


@router.get("/manager/units")
def manager_units(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, PROPERTY_MANAGER)
    return dashboard_service.get_manager_units(
        db, current_user.id, membership.organization_id
    )


@router.get("/manager/tenants")
def manager_tenants(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, PROPERTY_MANAGER)
    return dashboard_service.get_manager_tenants(
        db, current_user.id, membership.organization_id
    )


@router.get("/manager/leases")
def manager_leases(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, PROPERTY_MANAGER)
    return dashboard_service.get_manager_leases(
        db, current_user.id, membership.organization_id
    )


# ─── Owner / Landlord (organization-wide) ───

@router.get("/owner/summary")
def owner_summary(
    property_id: str = Query(None),
    months: int = Query(6, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, LANDLORD)
    return dashboard_service.get_owner_summary(
        db, membership.organization_id, property_id, months
    )


# ─── Finance (and Landlord, who can see everything) ───

@router.get("/finance/summary", response_model=FinanceSummaryResponse)
def finance_summary(
    property_id: str = Query(None),
    months: int = Query(6, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, FINANCE, LANDLORD)
    property_ids = _narrow(_finance_scope(db, current_user, membership), property_id)
    return dashboard_service.get_finance_summary(
        db, membership.organization_id, property_ids, months
    )


@router.get("/finance/recent-payments")
def finance_recent_payments(
    property_id: str = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, FINANCE, LANDLORD)
    property_ids = _narrow(_finance_scope(db, current_user, membership), property_id)
    return dashboard_service.get_finance_recent_payments(
        db, membership.organization_id, property_ids=property_ids
    )


# ─── Tenant ───

@router.get("/tenant/me", response_model=TenantDashboardResponse)
def tenant_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, TENANT)
    return dashboard_service.get_tenant_dashboard(
        db, current_user.id, membership.organization_id
    )


@router.get("/tenant/payments")
def tenant_payments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, TENANT)
    return dashboard_service.get_tenant_payments(
        db, current_user.id, membership.organization_id
    )


@router.get("/tenant/charges")
def tenant_charges(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, TENANT)
    return dashboard_service.get_tenant_charges(
        db, current_user.id, membership.organization_id
    )


@router.get("/tenant/inspections")
def tenant_inspections(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = _membership(db, current_user)
    _require(membership, TENANT)
    return dashboard_service.get_tenant_inspections(
        db, current_user.id, membership.organization_id
    )
