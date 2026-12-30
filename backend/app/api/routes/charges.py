# backend/app/api/routes/charges.py
#
# Dec 2026 — role scoping (services/access_scope.py):
#   - list / get: landlord sees the whole org; finance and property managers
#     only charges on leases in their assigned properties; a tenant only
#     their own.
#   - edit (Bundle 1): landlord or finance; finance only within their scope.
#   - generate-monthly: landlord bills every active lease; finance only the
#     leases in their assigned properties; other roles 403.
#
# Dec 2026 Item 12: status=outstanding returns every charge type that still
# owes a balance (rent, water, garbage, electricity, service charge) except
# deposits.
#
# Dec 2026 (Item E): list_charges takes optional from_date / to_date on
# due_date (additive), applied server-side so they work with pagination.
#
# Dec 2026 (Item 9): generate-monthly skips leases on units that are blocked,
# under repair or frozen — no rent or utility charges for them. The response
# reports how many were skipped this way ("excluded").
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session
import uuid
from datetime import date, datetime

from app.db.deps import get_db
from app.api.deps import get_current_user, require_money_role
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.models.lease import Lease
from app.models.unit import Unit, UNBILLED_STATUSES
from app.models.property import Property
from app.models.tenant import Tenant
from app.models.charge import Charge
from app.models.payment import Payment
from app.core.roles import FINANCE, MONEY_ROLES
from app.schemas.finance import ChargeUpdate
from app.services.audit_service import log_action
from app.services.messaging import notify_rent_due_for_charges
from app.services.billing_service import recompute_lease_settlement, tenancy_lease_ids
from app.services.deposit_service import deposit_label
from app.services.access_scope import lease_visible, visible_lease_ids, role_of

router = APIRouter(prefix="/charges", tags=["Charges"])


def get_user_org(user, db):
    membership = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).first()
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    return membership


def lease_account_credit(db, lease_id, cache=None):
    """Lease-level credit (overpayment): total payments minus total charges for
    the lease, when positive. This is the money that isn't attached to any
    single charge -- a charge settles at most to balance 0, so overpayment lives
    on the lease. Returns 0.0 when the lease is square or owing.

    `cache` (a dict keyed by lease_id) lets list_charges compute this once per
    lease instead of once per charge row.

    Bundle 2: summed across the tenancy chain, so credit carried over from a
    unit the tenant transferred out of shows on the current lease.
    """
    if cache is not None and lease_id in cache:
        return cache[lease_id]

    chain_ids = tenancy_lease_ids(db, lease_id)
    paid = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.lease_id.in_(chain_ids))
        .scalar()
    ) or 0
    charged = (
        db.query(func.coalesce(func.sum(Charge.amount), 0))
        .filter(Charge.lease_id.in_(chain_ids))
        .scalar()
    ) or 0

    credit = float(paid) - float(charged)
    credit = credit if credit > 0 else 0.0

    if cache is not None:
        cache[lease_id] = credit
    return credit


def enrich_charge(charge, db, credit_cache=None):
    lease = db.query(Lease).filter(Lease.id == charge.lease_id).first()
    tenant = db.query(Tenant).filter(Tenant.id == lease.tenant_id).first() if lease else None
    unit = db.query(Unit).filter(Unit.id == lease.unit_id).first() if lease else None
    prop = db.query(Property).filter(Property.id == unit.property_id).first() if unit else None

    amount = float(charge.amount)
    amount_paid = float(charge.amount_paid or 0)

    # Sprint 7 cleanup: charge_type on every row (with 'rent' fallback for any
    # historical rent charges that might have NULL — deposit charges have
    # always been created with an explicit type).
    ctype = charge.charge_type or "rent"

    # Sprint 7 cleanup: lease-level credit surfaces ONLY on rent rows.
    #
    # `account_credit` is a lease-wide sum (total paid - total charged, when
    # positive). Previously we stamped it on every charge of the lease, which
    # made a fully-settled deposit row still show a phantom "-5,000" credit
    # whenever the tenant had over-paid or under-paid rent elsewhere.
    #
    # Now deposit rows always show their own per-charge balance (0 when fully
    # paid, positive when unpaid). Any lease-level surplus is confined to the
    # rent row — that's where deficit / overpayment belongs, and it stops
    # deposit rows from lying about their own state.
    if ctype == "deposit":
        credit = 0.0
    else:
        credit = lease_account_credit(db, charge.lease_id, credit_cache)

    return {
        "id": charge.id, "organization_id": charge.organization_id,
        "lease_id": charge.lease_id, "amount": amount,
        "amount_paid": amount_paid,
        "balance": amount - amount_paid,
        "account_credit": credit,
        "due_date": charge.due_date, "billing_month": charge.billing_month,
        "status": charge.status,
        "charge_type": ctype,
        # Bundle 3: which deposit, and a ready-made label ("Water deposit").
        "deposit_kind": (charge.deposit_kind or "base") if ctype == "deposit" else None,
        "deposit_label": deposit_label(charge.deposit_kind) if ctype == "deposit" else None,
        "created_at": charge.created_at,
        "updated_at": charge.updated_at,
        "tenant_name": tenant.full_name if tenant else None,
        "unit_name": unit.name if unit else None,
        "property_name": prop.name if prop else None,
    }


@router.post("/generate-monthly")
def generate_monthly_charges(
    background_tasks: BackgroundTasks,
    billing_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    org_id = membership.organization_id
    # Dec 2026 role scoping: only landlord and finance run billing; finance
    # bills only the leases in their assigned properties.
    if role_of(membership) not in MONEY_ROLES:
        raise HTTPException(status_code=403, detail="Access denied: finance or landlord role required")
    if not billing_date:
        billing_date = date.today()
    billing_month = billing_date.replace(day=1)
    lease_query = db.query(Lease).filter(Lease.organization_id == org_id, Lease.status == "active")
    scoped = visible_lease_ids(db, current_user, membership)
    if scoped is not None:
        if not scoped:
            return {"message": "Billing complete: 0 charges created, 0 already existed", "created": 0, "skipped": 0, "excluded": 0}
        lease_query = lease_query.filter(Lease.id.in_(scoped))

    # Item 9: leave out units that are blocked, under repair or frozen.
    # Outer join + an explicit "no unit row" case, so a lease whose unit
    # can't be found is still billed exactly as before (an inner join, or a
    # NOT over NULL columns, would silently drop it).
    lease_query = lease_query.outerjoin(Unit, Unit.id == Lease.unit_id)
    unbilled = and_(
        Unit.id.isnot(None),
        or_(Unit.status.in_(UNBILLED_STATUSES), Unit.is_frozen == True),  # noqa: E712
    )
    billable = or_(
        Unit.id.is_(None),
        and_(Unit.status.notin_(UNBILLED_STATUSES), Unit.is_frozen == False),  # noqa: E712
    )
    excluded = lease_query.filter(unbilled).count()
    active_leases = lease_query.filter(billable).all()

    # Collect the IDs of newly-created charges so we can fire one
    # rent_due_reminder per tenant in a single background task batch.
    new_charge_ids: list[str] = []
    affected_lease_ids: set[str] = set()
    skipped = 0

    for lease in active_leases:
        # Bundle 2: check the whole tenancy chain, not just this lease. After a
        # transfer, the transfer month's rent was already billed on the old
        # lease — billing the new lease too would charge the tenant twice.
        # The new unit is billed from the next month.
        chain_ids = tenancy_lease_ids(db, lease.id)
        existing = db.query(Charge).filter(
            Charge.lease_id.in_(chain_ids),
            Charge.billing_month == billing_month,
        ).first()
        if existing:
            skipped += 1
            continue
        try:
            due = billing_date.replace(day=lease.billing_day)
        except ValueError:
            due = billing_date.replace(day=28)
        # Sprint 7 cleanup: set charge_type explicitly so the UI type column
        # is always populated. Mirrors how create_lease sets charge_type
        # explicitly for deposit charges — no more relying on the model
        # default for rent.
        charge = Charge(
            id=str(uuid.uuid4()),
            organization_id=org_id,
            lease_id=lease.id,
            amount=lease.rent_amount,
            charge_type="rent",
            due_date=due,
            billing_month=billing_month,
            status="pending",
        )
        db.add(charge)
        new_charge_ids.append(charge.id)
        affected_lease_ids.add(lease.id)

        # ─── Water charge (metered) ─────────────────────────────────────
        # Only billed when rate > 0 AND both readings set AND consumption > 0.
        if (
            lease.water_per_unit_rate
            and float(lease.water_per_unit_rate) > 0
            and lease.water_previous_reading is not None
            and lease.water_current_reading is not None
        ):
            units_used = float(lease.water_current_reading) - float(
                lease.water_previous_reading
            )
            if units_used > 0:
                water_amount = round(
                    units_used * float(lease.water_per_unit_rate), 2
                )
                water_charge = Charge(
                    id=str(uuid.uuid4()),
                    organization_id=org_id,
                    lease_id=lease.id,
                    amount=water_amount,
                    charge_type="water",
                    due_date=due,
                    billing_month=billing_month,
                    status="pending",
                )
                db.add(water_charge)
                new_charge_ids.append(water_charge.id)
                # advance readings for next cycle
                lease.water_previous_reading = lease.water_current_reading
                lease.water_last_read_at = billing_date

        # ─── Garbage (flat monthly) ─────────────────────────────────────
        if lease.garbage_monthly and float(lease.garbage_monthly) > 0:
            db.add(
                Charge(
                    id=str(uuid.uuid4()),
                    organization_id=org_id,
                    lease_id=lease.id,
                    amount=float(lease.garbage_monthly),
                    charge_type="garbage",
                    due_date=due,
                    billing_month=billing_month,
                    status="pending",
                )
            )

        # ─── Electricity (flat monthly) ─────────────────────────────────
        if lease.electricity_monthly and float(lease.electricity_monthly) > 0:
            db.add(
                Charge(
                    id=str(uuid.uuid4()),
                    organization_id=org_id,
                    lease_id=lease.id,
                    amount=float(lease.electricity_monthly),
                    charge_type="electricity",
                    due_date=due,
                    billing_month=billing_month,
                    status="pending",
                )
            )

        # ─── Service charge (flat monthly) ──────────────────────────────
        if lease.service_charge_monthly and float(lease.service_charge_monthly) > 0:
            db.add(
                Charge(
                    id=str(uuid.uuid4()),
                    organization_id=org_id,
                    lease_id=lease.id,
                    amount=float(lease.service_charge_monthly),
                    charge_type="service_charge",
                    due_date=due,
                    billing_month=billing_month,
                    status="pending",
                )
            )

    created = len(new_charge_ids)

    # Re-settle each lease that got a new charge so any existing credit is
    # applied immediately and the new charge's amount_paid/status are correct.
    if affected_lease_ids:
        db.flush()
        for lid in affected_lease_ids:
            recompute_lease_settlement(db, lid)

    if created > 0:
        log_action(db, org_id, current_user.id, "billing", "charge", "batch", f"Generated {created} monthly charges for {billing_month}")
    db.commit()

    # Send rent_due_reminder WhatsApp to each tenant whose lease just
    # got a fresh charge. The helper opens its own DB session and
    # commits each send individually so one failure doesn't poison the rest.
    if new_charge_ids:
        background_tasks.add_task(notify_rent_due_for_charges, new_charge_ids)

    message = f"Billing complete: {created} charges created, {skipped} already existed"
    if excluded:
        message += f", {excluded} unit{'s' if excluded != 1 else ''} not billed (blocked, under repair or frozen)"
    return {"message": message, "created": created, "skipped": skipped, "excluded": excluded}


@router.get("/")
def list_charges(
    status: str = Query(None),
    lease_id: str = Query(None),
    property_id: str = Query(None),
    search: str = Query(None),
    charge_type: Optional[str] = None,  # plain None, not Query(None) (TESTING.md §2.5)
    limit: int = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    # Item E: due-date range. Plain None defaults so direct calls in tests
    # don't need to pass them.
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
):
    """
    List charges.

    Pagination (Sprint 6.2 #3): when `limit` is provided, the backend
    returns { items, total, limit, offset }. When `limit` is omitted, it
    returns the bare list (unchanged) so existing callers keep working.

    Search (Sprint 7.5 Group A): `search` filters across the FULL dataset
    (not just the current page) by tenant name, property name, unit name,
    charge type and status. The filter is applied in the same org-scoped
    query as pagination so search + filters + pagination compose correctly.
    """
    membership = get_user_org(current_user, db)
    org_id = membership.organization_id
    today = date.today()
    query = db.query(Charge).filter(Charge.organization_id == org_id)

    if status == "overdue":
        # Option A: "overdue" = anything past its due date that still owes a
        # balance. This catches fully-unpaid AND partially-paid-but-late
        # charges, so late money never hides behind a "partial" status.
        query = query.filter(Charge.due_date < today, Charge.amount_paid < Charge.amount)
    elif status == "outstanding":
        # Item 12: every charge that still owes a balance, regardless of due
        # date — rent, water, garbage, electricity, service charge — except
        # deposits. A NULL type is an old rent row, so it's kept.
        query = query.filter(
            Charge.amount_paid < Charge.amount,
            or_(Charge.charge_type.is_(None), Charge.charge_type != "deposit"),
        )
    elif status == "pending":
        # "pending" = still unpaid and not yet past its due date. Charges whose
        # due date has passed are reported as "overdue" (see above), so scoping
        # this filter to due_date >= today keeps the two mutually exclusive —
        # otherwise every aged unpaid charge would show up under both filters
        # and be relabelled "overdue" inside the pending list.
        query = query.filter(Charge.status == "pending", Charge.due_date >= today)
    elif status:
        query = query.filter(Charge.status == status)

    if lease_id:
        query = query.filter(Charge.lease_id == lease_id)
    if from_date:
        query = query.filter(Charge.due_date >= from_date)
    if to_date:
        query = query.filter(Charge.due_date <= to_date)
    if charge_type:
        query = query.filter(Charge.charge_type == charge_type)
    if property_id:
        lease_ids = db.query(Lease.id).join(Unit, Lease.unit_id == Unit.id).filter(Unit.property_id == property_id).subquery()
        query = query.filter(Charge.lease_id.in_(lease_ids))

    # Full-dataset search: join to tenant/unit/property once and filter with a
    # case-insensitive match across the relevant text fields.
    if search and search.strip():
        q = f"%{search.strip()}%"
        query = (
            query.join(Lease, Lease.id == Charge.lease_id)
            .outerjoin(Tenant, Tenant.id == Lease.tenant_id)
            .join(Unit, Unit.id == Lease.unit_id)
            .join(Property, Property.id == Unit.property_id)
            .filter(
                or_(
                    Tenant.full_name.ilike(q),
                    Property.name.ilike(q),
                    Unit.name.ilike(q),
                    Charge.status.ilike(q),
                    Charge.charge_type.ilike(q),
                )
            )
        )

    # Role scoping (Dec 2026, extends the earlier finance rule): finance and
    # property managers see only their assigned properties, a tenant only
    # their own charges. Empty scope => nothing (strict).
    scoped_lease_ids = visible_lease_ids(db, current_user, membership)
    if scoped_lease_ids is not None:
        if not scoped_lease_ids:
            return {"items": [], "total": 0, "limit": limit, "offset": offset} if limit is not None else []
        query = query.filter(Charge.lease_id.in_(scoped_lease_ids))

    query = query.order_by(Charge.due_date.desc())

    def _process(charges):
        # A fully-unpaid charge that has aged past its due date displays as
        # "overdue". Partially-paid charges keep their "partial" status (their
        # balance is shown and flagged in the UI instead).
        mutated = False
        for c in charges:
            if c.status == "pending" and c.due_date < today:
                c.status = "overdue"
                mutated = True
        if mutated:
            db.commit()
        # Compute each lease's credit once, not once per charge row.
        credit_cache: dict = {}
        return [enrich_charge(c, db, credit_cache) for c in charges]

    # Paginated envelope when limit is given.
    if limit is not None:
        total = query.count()
        charges = query.offset(offset).limit(limit).all()
        return {
            "items": _process(charges),
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    # Backward-compatible bare list.
    charges = query.all()
    return _process(charges)


@router.get("/{charge_id}")
def get_charge(charge_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = get_user_org(current_user, db)
    charge = db.query(Charge).filter(Charge.id == charge_id, Charge.organization_id == membership.organization_id).first()
    if not charge or not lease_visible(db, current_user, membership, charge.lease_id):
        raise HTTPException(status_code=404, detail="Charge not found")
    return enrich_charge(charge, db)


@router.put("/{charge_id}")
def update_charge(
    charge_id: str,
    payload: ChargeUpdate,
    deps=Depends(require_money_role),
):
    """
    Edit an existing charge. Only Finance and Landlord roles allowed.

    Editable fields: amount, due_date.
    Guard: if amount_paid > 0 and new amount < amount_paid, reject with 400.
    Returns the same shape as GET /{charge_id} for in-place row updates.
    """
    current_user, membership, db = deps
    # Defense in depth: verify role (require_money_role dependency does this too)
    role = membership.role.name if membership.role else None
    if role not in MONEY_ROLES:
        raise HTTPException(status_code=403, detail="Access denied: finance or landlord role required")
    org_id = membership.organization_id

    charge = db.query(Charge).filter(
        Charge.id == charge_id,
        Charge.organization_id == org_id
    ).first()
    if not charge:
        raise HTTPException(status_code=404, detail="Charge not found")
    # Dec 2026: finance may only edit charges in their assigned properties.
    if not lease_visible(db, current_user, membership, charge.lease_id):
        raise HTTPException(status_code=404, detail="Charge not found")

    # Guard: cannot lower charge amount below amount already paid
    if charge.amount_paid > 0 and payload.amount is not None and payload.amount < float(charge.amount_paid):
        raise HTTPException(
            status_code=400,
            detail="Cannot lower charge below amount already paid. Adjust the payment first."
        )

    # Capture old values for audit log (only editable fields)
    editable_fields = ["amount", "due_date"]
    old_values = {field: getattr(charge, field) for field in editable_fields}
    # Convert date objects to ISO strings for JSON serialization
    old_values = {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in old_values.items()}

    # Apply only provided fields
    update_data = payload.dict(exclude_unset=True)
    if not update_data:
        # No fields to update — return unchanged entity
        return enrich_charge(charge, db)

    for field, value in update_data.items():
        setattr(charge, field, value)

    charge.updated_at = datetime.utcnow()

    # Re-settle this lease's charges after charge edit
    recompute_lease_settlement(db, charge.lease_id)

    # Audit log with old and new values (convert dates to strings for JSON)
    new_values = {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in update_data.items()}
    log_action(
        db=db,
        organization_id=org_id,
        user_id=current_user.id,
        action="update",
        entity_type="charge",
        entity_id=charge.id,
        description=f"Charge updated for lease {charge.lease_id}",
        old_values=old_values,
        new_values=new_values,
    )

    db.commit()
    db.refresh(charge)

    return enrich_charge(charge, db)
