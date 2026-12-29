# backend/app/api/routes/payments.py
#
# Dec 2026 — role scoping (services/access_scope.py):
#   - record: landlord or finance only; finance only on leases in their
#     assigned properties.
#   - edit: landlord or finance (Bundle 1); finance only within their scope.
#   - list / get: landlord sees the whole org; finance and property managers
#     only payments on leases in their assigned properties; a tenant only
#     their own.
#
# Dec 2026 (Item D): list_payments takes optional payment_method,
# payment_type, from_date and to_date filters (additive — omitted = no
# filter). Applied server-side so they work with pagination.
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session
import uuid
from datetime import date, datetime

from app.db.deps import get_db
from app.api.deps import get_current_user, require_money_role
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.models.tenant import Tenant
from app.models.lease import Lease
from app.models.charge import Charge
from app.models.payment import Payment
from app.core.roles import FINANCE, MONEY_ROLES
from app.schemas.finance import PaymentCreate, PaymentUpdate
from app.services.audit_service import log_action
from app.services.messaging import notify_payment_received
from app.services.billing_service import recompute_lease_settlement
from app.services.access_scope import lease_visible, visible_lease_ids

router = APIRouter(prefix="/payments", tags=["Payments"])

# Accepted payment types. Rent is the default for backward compatibility.
VALID_PAYMENT_TYPES = {"rent", "deposit"}


def get_user_org(user: User, db: Session):
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    return membership


@router.post("/")
def record_payment(
    payload: PaymentCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)
    org_id = membership.organization_id

    # Dec 2026 role scoping: only landlord and finance record payments.
    role = membership.role.name if membership.role else None
    if role not in MONEY_ROLES:
        raise HTTPException(status_code=403, detail="Access denied: finance or landlord role required")

    tenant = (
        db.query(Tenant)
        .filter(Tenant.id == payload.tenant_id, Tenant.organization_id == org_id)
        .first()
    )
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    lease = (
        db.query(Lease)
        .filter(Lease.id == payload.lease_id, Lease.organization_id == org_id)
        .first()
    )
    if not lease:
        raise HTTPException(status_code=404, detail="Lease not found")
    # Finance: only leases in their assigned properties. The tenant must be
    # the tenant on that lease, so a payment can't be pinned on someone else.
    if not lease_visible(db, current_user, membership, lease.id):
        raise HTTPException(status_code=404, detail="Lease not found")
    if lease.tenant_id != tenant.id:
        raise HTTPException(status_code=400, detail="That lease does not belong to this tenant")

    # Sprint 6.2 (#7): payment_type tags whether this settles rent or the
    # deposit. Read defensively so it works whether or not the schema field
    # is present; default "rent" preserves existing behaviour.
    payment_type = getattr(payload, "payment_type", None) or "rent"
    if payment_type not in VALID_PAYMENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid payment_type. Choose from: {VALID_PAYMENT_TYPES}",
        )

    payment = Payment(
        id=str(uuid.uuid4()),
        organization_id=org_id,
        tenant_id=payload.tenant_id,
        lease_id=payload.lease_id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        reference=payload.reference,
        payment_date=payload.payment_date,
        payment_type=payment_type,
    )
    db.add(payment)
    db.flush()  # make the new payment visible to the settlement sum

    # Re-settle this lease's charges against its cumulative payments. Rent
    # payments settle rent charges (oldest-first); deposit payments settle the
    # deposit charge — the two pools never cross. See billing_service.
    recompute_lease_settlement(db, payload.lease_id)

    log_action(
        db=db,
        organization_id=org_id,
        user_id=current_user.id,
        action="payment",
        entity_type="payment",
        entity_id=payment.id,
        description=f"{payment_type.capitalize()} payment of {payload.amount} recorded for {tenant.full_name} via {payload.payment_method}",
        new_values={
            "amount": payload.amount,
            "payment_method": payload.payment_method,
            "payment_type": payment_type,
            "reference": payload.reference,
            "tenant": tenant.full_name,
        },
    )

    db.commit()
    db.refresh(payment)

    # Fire-and-forget WhatsApp receipt to the tenant. Decoupled from
    # the HTTP response so a slow Meta API call doesn't slow down the
    # admin recording a payment.
    background_tasks.add_task(notify_payment_received, payment.id)

    return {
        "id": payment.id,
        "organization_id": payment.organization_id,
        "tenant_id": payment.tenant_id,
        "lease_id": payment.lease_id,
        "amount": float(payment.amount),
        "payment_method": payment.payment_method,
        "payment_type": payment.payment_type,
        "reference": payment.reference,
        "payment_date": payment.payment_date,
        "created_at": payment.created_at,
        "tenant_name": tenant.full_name,
    }


def _serialize(p: Payment, tenant_name: str) -> dict:
    return {
        "id": p.id, "organization_id": p.organization_id,
        "tenant_id": p.tenant_id, "lease_id": p.lease_id,
        "amount": float(p.amount), "payment_method": p.payment_method,
        "payment_type": p.payment_type,
        "reference": p.reference, "payment_date": p.payment_date,
        "created_at": p.created_at,
        "updated_at": p.updated_at,
        "tenant_name": tenant_name,
    }


@router.get("/")
def list_payments(
    tenant_id: str = Query(None),
    lease_id: str = Query(None),
    property_id: str = Query(None),
    search: str = Query(None),
    limit: int = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    # Item D filters. Plain None defaults (still query params in FastAPI) so
    # tests calling the route function directly don't need to pass them.
    payment_method: Optional[str] = None,
    payment_type: Optional[str] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
):
    """
    List payments.

    Filters (Item D): payment_method (mpesa / cash / bank), payment_type
    (rent / deposit), from_date / to_date on payment_date (inclusive).

    Pagination (Sprint 6.2 #3): when `limit` is provided, returns a paginated
    envelope { items, total, limit, offset }. When `limit` is omitted, returns
    the bare list (unchanged) so existing callers keep working.

    Search (Sprint 7.5 Group A): `search` filters across the FULL dataset by
    tenant name, reference and payment method, in the same org-scoped query as
    pagination so search + filters + pagination compose correctly.
    """
    membership = get_user_org(current_user, db)
    org_id = membership.organization_id
    role = membership.role.name if membership.role else None
    query = db.query(Payment).filter(Payment.organization_id == org_id)

    if tenant_id:
        query = query.filter(Payment.tenant_id == tenant_id)
    if lease_id:
        query = query.filter(Payment.lease_id == lease_id)
    if property_id:
        from app.models.unit import Unit
        lease_ids = (
            db.query(Lease.id).join(Unit, Lease.unit_id == Unit.id)
            .filter(Unit.property_id == property_id).subquery()
        )
        query = query.filter(Payment.lease_id.in_(lease_ids))

    if payment_method:
        query = query.filter(Payment.payment_method == payment_method)
    if payment_type:
        query = query.filter(Payment.payment_type == payment_type)
    if from_date:
        query = query.filter(Payment.payment_date >= from_date)
    if to_date:
        query = query.filter(Payment.payment_date <= to_date)

    # Full-dataset search across tenant name, reference and method.
    if search and search.strip():
        q = f"%{search.strip()}%"
        query = (
            query.join(Tenant, Tenant.id == Payment.tenant_id)
            .filter(
                or_(
                    Tenant.full_name.ilike(q),
                    Payment.reference.ilike(q),
                    Payment.payment_method.ilike(q),
                )
            )
        )

    # Role scoping (Dec 2026, extends the Sprint finance rule): finance and
    # property managers see only their assigned properties, a tenant only
    # their own payments. Empty scope => nothing (strict).
    scoped_lease_ids = visible_lease_ids(db, current_user, membership)
    if scoped_lease_ids is not None:
        if not scoped_lease_ids:
            return {"items": [], "total": 0, "limit": limit, "offset": offset} if limit is not None else []
        query = query.filter(Payment.lease_id.in_(scoped_lease_ids))

    query = query.order_by(Payment.payment_date.desc())

    # Resolve tenant names in one query to avoid N+1.
    def _rows_to_dicts(rows):
        tenant_ids = {p.tenant_id for p in rows}
        name_map = {}
        if tenant_ids:
            name_map = {
                t.id: t.full_name
                for t in db.query(Tenant).filter(Tenant.id.in_(tenant_ids)).all()
            }
        return [_serialize(p, name_map.get(p.tenant_id)) for p in rows]

    # Paginated envelope when limit is given.
    if limit is not None:
        total = query.count()
        rows = query.offset(offset).limit(limit).all()
        return {
            "items": _rows_to_dicts(rows),
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    # Backward-compatible bare list.
    rows = query.all()
    return _rows_to_dicts(rows)


@router.get("/{payment_id}")
def get_payment(
    payment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = get_user_org(current_user, db)
    payment = (
        db.query(Payment).filter(
            Payment.id == payment_id,
            Payment.organization_id == membership.organization_id
        ).first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if not lease_visible(db, current_user, membership, payment.lease_id):
        raise HTTPException(status_code=404, detail="Payment not found")

    tenant = db.query(Tenant).filter(Tenant.id == payment.tenant_id).first()
    return _serialize(payment, tenant.full_name if tenant else None)


@router.put("/{payment_id}")
def update_payment(
    payment_id: str,
    payload: PaymentUpdate,
    deps=Depends(require_money_role),
):
    """
    Edit an existing payment. Only Finance and Landlord roles allowed.

    Editable fields: amount, payment_method, reference, payment_date, payment_type.
    Returns the same shape as GET /{payment_id} for in-place row updates.
    """
    current_user, membership, db = deps
    # Defense in depth: verify role (require_money_role dependency does this too)
    role = membership.role.name if membership.role else None
    if role not in MONEY_ROLES:
        raise HTTPException(status_code=403, detail="Access denied: finance or landlord role required")
    org_id = membership.organization_id

    payment = (
        db.query(Payment).filter(
            Payment.id == payment_id,
            Payment.organization_id == org_id
        ).first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    # Dec 2026: finance may only edit payments in their assigned properties.
    if not lease_visible(db, current_user, membership, payment.lease_id):
        raise HTTPException(status_code=404, detail="Payment not found")

    # Capture old values for audit log (only editable fields)
    editable_fields = ["amount", "payment_method", "reference", "payment_date", "payment_type"]
    old_values = {field: getattr(payment, field) for field in editable_fields}
    # Convert date objects to ISO strings for JSON serialization
    old_values = {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in old_values.items()}

    # Apply only provided fields
    update_data = payload.dict(exclude_unset=True)
    if not update_data:
        # No fields to update — return unchanged entity (or could 400)
        tenant = db.query(Tenant).filter(Tenant.id == payment.tenant_id).first()
        return _serialize(payment, tenant.full_name if tenant else None)

    # Validate payment_type if provided
    if "payment_type" in update_data:
        if update_data["payment_type"] not in VALID_PAYMENT_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid payment_type. Choose from: {VALID_PAYMENT_TYPES}",
            )

    for field, value in update_data.items():
        setattr(payment, field, value)

    payment.updated_at = datetime.utcnow()

    # Re-settle this lease's charges after payment edit
    recompute_lease_settlement(db, payment.lease_id)

    # Audit log with old and new values (convert dates to strings for JSON)
    new_values = {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in update_data.items()}
    log_action(
        db=db,
        organization_id=org_id,
        user_id=current_user.id,
        action="update",
        entity_type="payment",
        entity_id=payment.id,
        description=f"Payment updated for tenant {payment.tenant_id}",
        old_values=old_values,
        new_values=new_values,
    )

    # NOTE: Do NOT fire notify_payment_received background task here.
    # Editing a payment is a correction, not a new payment — sending a
    # WhatsApp receipt would duplicate the tenant notification.

    db.commit()
    db.refresh(payment)

    tenant = db.query(Tenant).filter(Tenant.id == payment.tenant_id).first()
    return _serialize(payment, tenant.full_name if tenant else None)
