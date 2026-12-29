# backend/app/services/dashboard_service.py
"""
Dashboard query layer (Sprint 4.5).

One function per dashboard section. Routes handle authz (which role may call
what) and hand us the resolved user_id + organization_id; we do the data work
and return plain dicts.

Scoping rules enforced here:
  - Manager: only properties assigned to them in property_managers, and only
    within their own organization. Units / tenants / leases are all derived
    from those assigned properties.
  - Owner/Landlord: organization-wide portfolio + money (every property).
  - Finance: organization-wide by default, OR restricted to a passed-in set of
    property_ids (the finance user's assigned properties — see finance_scope).
  - Tenant: only the tenant row linked to their user account (tenants.user_id),
    and that tenant's own leases / charges / payments.

Occupancy note: a Unit has no "occupied" flag. A unit is occupied iff it has an
active lease -- the same definition finance.py already uses.

Overdue note (Sprint 4.5 partial-payment fix, Option A): "overdue" means a
charge that is past its due date and still has a balance (amount_paid < amount).
This matches the Billing page's Overdue tab and catches partially-paid-but-late
charges too.

Sprint 6.2 (#7) deposit split: money figures (expected_rent, total_collected,
outstanding, overdue) count RENT ONLY. Deposits are reported separately as
deposits_held so they never inflate rent-collection figures. Rent filtering:
Charge.charge_type == "rent" and Payment.payment_type == "rent".

Sprint 7 cleanup: deposits_held was ambiguous — it was actually "deposits
expected" (sum of active-lease deposit amounts). Split into two figures:
  - deposits_expected  → sum of active-lease deposit_amount (what we're
                          supposed to be holding)
  - deposits_collected → sum of active-lease deposit-typed payments (what
                          we've actually received)
The gap between them is uncollected deposit. `deposits_held` is retained as
an alias for `deposits_expected` so consumers not yet updated keep working.

Dec 2026 dashboard alignment: the six-month rent history (expected = rent
billed per month, collected = rent payments received per month) moved into
_monthly_rent_history() so the finance dashboard gets the same "this month"
figures and chart as the landlord dashboard. get_finance_summary now also
returns collected_this_month + monthly_rent_history. The history now treats an
empty lease scope as zero (previously a selected property with no leases fell
back to org-wide history).

Dec 2026 Item 12 (outstanding includes every charge type): outstanding,
unpaid and overdue figures count EVERY charge type except deposits — rent,
water, garbage, electricity, service charge. Deposits are reported on their
own (deposits_expected / deposits_collected) and never count as arrears.
_NOT_DEPOSIT keeps charges with no type (old rent rows) in.

Tenant rows (charges / payments) carry property_id + property_name + unit_name
+ lease_id so the tenant portal can group / filter by property (multi-lease
tenants rent across more than one property).
"""
import json
from datetime import date
from fastapi import HTTPException
from sqlalchemy import case, extract, func, or_
from sqlalchemy.orm import Session

from app.models.property import Property
from app.models.property_manager import PropertyManager
from app.models.unit import Unit
from app.models.tenant import Tenant
from app.models.lease import Lease
from app.models.charge import Charge
from app.models.payment import Payment
from app.models.lease_inspection import LeaseInspection
from app.models.inspection_item import InspectionItem
from app.services.finance_scope import lease_ids_for_properties


def _not_deposit():
    """Every charge type except deposits. A NULL charge_type is an old rent
    row, so it must count — a plain `!= "deposit"` would drop it in SQL."""
    return or_(Charge.charge_type.is_(None), Charge.charge_type != "deposit")


# ---------------------------------------------------------------------
# Property Manager
# ---------------------------------------------------------------------

def _assigned_property_ids(db: Session, user_id: str, org_id: str) -> list:
    """Property IDs assigned to this manager, scoped to their organization."""
    rows = (
        db.query(PropertyManager.property_id)
        .join(Property, Property.id == PropertyManager.property_id)
        .filter(
            PropertyManager.user_id == user_id,
            Property.organization_id == org_id,
        )
        .all()
    )
    return [r[0] for r in rows]


def get_manager_summary(db: Session, user_id: str, org_id: str, property_id: str = None) -> dict:
    assigned = _assigned_property_ids(db, user_id, org_id)
    # Narrow to a single assigned property if one is selected; else all assigned.
    if property_id and property_id in assigned:
        property_ids = [property_id]
    else:
        property_ids = assigned

    if not property_ids:
        return {
            "properties": 0, "units": 0, "occupied_units": 0,
            "vacant_units": 0, "tenants": 0, "active_leases": 0,
        }

    units = (
        db.query(func.count(Unit.id))
        .filter(Unit.property_id.in_(property_ids), Unit.is_active == True)  # noqa: E712
        .scalar()
    ) or 0

    occupied_units = (
        db.query(func.count(func.distinct(Lease.unit_id)))
        .join(Unit, Unit.id == Lease.unit_id)
        .filter(Unit.property_id.in_(property_ids), Lease.status == "active")
        .scalar()
    ) or 0

    active_leases = (
        db.query(func.count(Lease.id))
        .join(Unit, Unit.id == Lease.unit_id)
        .filter(Unit.property_id.in_(property_ids), Lease.status == "active")
        .scalar()
    ) or 0

    tenants = (
        db.query(func.count(func.distinct(Lease.tenant_id)))
        .join(Unit, Unit.id == Lease.unit_id)
        .filter(Unit.property_id.in_(property_ids), Lease.status == "active")
        .scalar()
    ) or 0

    return {
        "properties": len(property_ids),
        "units": units,
        "occupied_units": occupied_units,
        "vacant_units": max(units - occupied_units, 0),
        "tenants": tenants,
        "active_leases": active_leases,
    }


def get_manager_properties(db: Session, user_id: str, org_id: str) -> list:
    property_ids = _assigned_property_ids(db, user_id, org_id)
    if not property_ids:
        return []
    props = (
        db.query(Property)
        .filter(Property.id.in_(property_ids))
        .order_by(Property.name.asc())
        .all()
    )
    return [
        {"id": p.id, "name": p.name, "address": p.address, "city": p.city}
        for p in props
    ]


def get_manager_units(db: Session, user_id: str, org_id: str) -> list:
    """Units in the manager's assigned properties, with occupancy + tenant."""
    property_ids = _assigned_property_ids(db, user_id, org_id)
    if not property_ids:
        return []

    rows = (
        db.query(Unit, Property.id, Property.name)
        .join(Property, Property.id == Unit.property_id)
        .filter(Unit.property_id.in_(property_ids), Unit.is_active == True)  # noqa: E712
        .order_by(Property.name.asc(), Unit.name.asc())
        .all()
    )

    # Active lease per unit -> occupancy + current tenant.
    unit_ids = [u.id for u, _pid, _pname in rows]
    active_by_unit: dict = {}
    if unit_ids:
        lease_rows = (
            db.query(Lease, Tenant.full_name)
            .outerjoin(Tenant, Tenant.id == Lease.tenant_id)
            .filter(Lease.unit_id.in_(unit_ids), Lease.status == "active")
            .all()
        )
        for lease, tenant_name in lease_rows:
            active_by_unit[lease.unit_id] = tenant_name

    result = []
    for u, pid, pname in rows:
        tenant_name = active_by_unit.get(u.id)
        result.append({
            "id": u.id,
            "name": u.name,
            "property_id": pid,
            "property_name": pname,
            "rent_amount": float(u.rent_amount) if u.rent_amount is not None else None,
            "status": "occupied" if u.id in active_by_unit else "vacant",
            "tenant_name": tenant_name,
        })
    return result


def get_manager_tenants(db: Session, user_id: str, org_id: str) -> list:
    """Active tenancies in the manager's assigned properties (one row per
    active lease, so a tenant renting in two assigned properties shows twice,
    each with the relevant property/unit)."""
    property_ids = _assigned_property_ids(db, user_id, org_id)
    if not property_ids:
        return []

    rows = (
        db.query(Tenant, Property.id, Property.name, Unit.name)
        .join(Lease, Lease.tenant_id == Tenant.id)
        .join(Unit, Unit.id == Lease.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .filter(Unit.property_id.in_(property_ids), Lease.status == "active")
        .order_by(Tenant.full_name.asc())
        .all()
    )
    return [
        {
            "id": t.id,
            "full_name": t.full_name,
            "phone": t.phone,
            "email": t.email,
            "property_id": pid,
            "property_name": pname,
            "unit_name": uname,
        }
        for t, pid, pname, uname in rows
    ]


def get_manager_leases(db: Session, user_id: str, org_id: str) -> list:
    """All leases (any status) in the manager's assigned properties."""
    property_ids = _assigned_property_ids(db, user_id, org_id)
    if not property_ids:
        return []

    rows = (
        db.query(Lease, Tenant.full_name, Property.id, Property.name, Unit.name)
        .outerjoin(Tenant, Tenant.id == Lease.tenant_id)
        .join(Unit, Unit.id == Lease.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .filter(Unit.property_id.in_(property_ids))
        .order_by(Lease.start_date.desc())
        .all()
    )
    return [
        {
            "id": l.id,
            "tenant_name": tname,
            "property_id": pid,
            "property_name": pname,
            "unit_name": uname,
            "status": l.status,
            "start_date": l.start_date.isoformat() if l.start_date else None,
            "end_date": l.end_date.isoformat() if l.end_date else None,
            "rent_amount": float(l.rent_amount) if l.rent_amount is not None else None,
        }
        for l, tname, pid, pname, uname in rows
    ]


# ---------------------------------------------------------------------
# Shared: six-month rent history
# ---------------------------------------------------------------------

def _monthly_rent_history(db: Session, org_id: str, lease_ids=None, months: int = 6) -> list:
    """Rent expected vs collected plus deposit and total receipts for the last
    `months` calendar months, oldest first, current month last.

    expected             = RENT rent billed for that month (lease overlap)
    collected            = RENT payments received in that month
                           (Payment.payment_type == "rent")
    deposits_collected   = DEPOSIT payments received in that month
                           (Payment.payment_type == "deposit")
    total_receipts       = all cash receipts in that month (rent + deposits +
                           any other payment type)

    lease_ids=None => org-wide. lease_ids=[] => nothing in scope, all zeros
    (a property with no leases must not fall back to org-wide figures).
    """
    today = date.today()
    history = []
    for i in range(months - 1, -1, -1):
        y = today.year
        m = today.month - i
        while m <= 0:
            m += 12
            y -= 1
        month_key = f"{y:04d}-{m:02d}"

        if lease_ids is not None and not lease_ids:
            history.append({
                "month": month_key,
                "expected": 0.0,
                "collected": 0.0,
                "deposits_collected": 0.0,
                "total_receipts": 0.0,
            })
            continue

        import calendar
        first_day = date(y, m, 1)
        last_day = date(y, m, calendar.monthrange(y, m)[1])
        expected_q = db.query(func.coalesce(func.sum(
            Lease.rent_amount
            + func.coalesce(Lease.service_charge_monthly, 0)
            + func.coalesce(Lease.electricity_monthly, 0)
            + func.coalesce(Lease.garbage_monthly, 0)
        ), 0)).filter(
            Lease.organization_id == org_id,
            Lease.start_date <= last_day,
            or_(Lease.end_date.is_(None), Lease.end_date >= first_day),
        )
        water_q = db.query(func.coalesce(func.sum(Charge.amount), 0)).filter(
            Charge.organization_id == org_id,
            Charge.charge_type == "water",
            extract("year", Charge.billing_month) == y,
            extract("month", Charge.billing_month) == m,
        )
        # One grouped query for all receipt types, so rent, deposits and
        # other receipts cannot double-count and are aggregated by month.
        payments_q = db.query(
            func.coalesce(func.sum(case((Payment.payment_type == "rent", Payment.amount), else_=0)), 0),
            func.coalesce(func.sum(case((Payment.payment_type == "deposit", Payment.amount), else_=0)), 0),
            func.coalesce(func.sum(Payment.amount), 0),
        ).filter(
            Payment.organization_id == org_id,
            extract("year", Payment.payment_date) == y,
            extract("month", Payment.payment_date) == m,
        )
        if lease_ids is not None:
            expected_q = expected_q.filter(Lease.id.in_(lease_ids))
            payments_q = payments_q.filter(Payment.lease_id.in_(lease_ids))

        collected, deposits_collected, total_receipts = payments_q.first()
        water_expected = float(water_q.scalar() or 0)
        history.append({
            "month": month_key,
            "expected": float(expected_q.scalar() or 0) + water_expected,
            "collected": float(total_receipts or 0),
            "deposits_collected": float(deposits_collected or 0),
            "total_receipts": float(total_receipts or 0),
        })
    return history


def _period_totals(history: list) -> dict:
    """Aggregate a monthly history window into the Property Performance figures.

    Deposits are kept in their own bucket and never add to rent collected or
    lower the rent collection gap; total_receipts is the sum of every receipt
    type in the same window.
    """
    expected = sum(float(h.get("expected") or 0) for h in history)
    collected = sum(float(h.get("collected") or 0) for h in history)
    deposits = sum(float(h.get("deposits_collected") or 0) for h in history)
    receipts = sum(float(h.get("total_receipts") or 0) for h in history)
    return {
        "months": len(history),
        "expected_rent": expected,
        "rent_collected": collected,
        "deposits_collected": deposits,
        "total_receipts": receipts,
        "collection_gap": expected - collected,
        "collection_rate": round((collected / expected) * 100, 2) if expected else 0.0,
    }


# ---------------------------------------------------------------------
# Finance
# ---------------------------------------------------------------------

def get_finance_summary(db: Session, org_id: str, property_ids=None, months: int = 6) -> dict:
    """Org-wide money summary. If property_ids is provided (a FINANCE user's
    assigned properties), restrict every figure to leases in those properties;
    an empty list => all zeros (strict scoping). property_ids=None => org-wide
    (landlord / owner summary).

    Sprint 6.2 (#7): all rent money figures count RENT ONLY —
    Payment.payment_type == "rent" and Charge.charge_type == "rent" — so the
    security deposit never inflates collected/outstanding.

    Sprint 7 cleanup: deposits reported as two figures:
      - deposits_expected  = active-lease deposit_amount sum (obligation)
      - deposits_collected = deposit-typed payments on active leases (received)
    `deposits_held` retained as an alias for deposits_expected for consumers
    (e.g. FinanceSummaryResponse schema) not yet updated.

    Dec 2026 (property performance): monthly_rent_history carries rent,
    deposit and total-receipt figures per month. `period_totals` aggregates the
    requested window for Property Performance; deposits stay separate from
    rent collected and never reduce the rent collection gap.
    """
    today = date.today()

    lease_ids = None
    if property_ids is not None:
        lease_ids = lease_ids_for_properties(db, property_ids)
        if not lease_ids:
            empty_history = _monthly_rent_history(db, org_id, [], months)
            empty_period = _period_totals(empty_history)
            return {
                "total_collected": 0.0,
                "expected_rent": 0.0,
                "outstanding_balance": 0.0,
                "overdue_charges": 0,
                "unpaid_charges": 0,
                "deposits_expected": 0.0,
                "deposits_collected": 0.0,
                "deposits_held": 0.0,  # legacy alias — see docstring
                "collected_this_month": 0.0,
                "total_receipts_this_month": 0.0,
                "deposits_collected_this_month": 0.0,
                "period_totals": empty_period,
                "expected_rent_period": empty_period["expected_rent"],
                "rent_collected_period": empty_period["rent_collected"],
                "deposits_collected_period": empty_period["deposits_collected"],
                "total_receipts_period": empty_period["total_receipts"],
                "collection_gap_period": empty_period["collection_gap"],
                "collection_rate_period": empty_period["collection_rate"],
                "monthly_rent_history": empty_history,
            }

    # Expected rent = sum of active leases' monthly rent (already rent-only).
    expected_q = (
        db.query(func.coalesce(func.sum(Lease.rent_amount), 0))
        .filter(Lease.organization_id == org_id, Lease.status == "active")
    )
    # Collected = RENT payments only (deposit and other receipts stay out).
    collected_q = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.organization_id == org_id, Payment.payment_type == "rent")
    )
    # Charged = every charge type except deposits (Item 12).
    charged_q = (
        db.query(func.coalesce(func.sum(Charge.amount), 0))
        .filter(Charge.organization_id == org_id, _not_deposit())
    )
    # Overdue (Option A): past due AND still owing a balance — every charge
    # type except deposits (Item 12).
    overdue_q = (
        db.query(func.count(Charge.id))
        .filter(
            Charge.organization_id == org_id,
            Charge.due_date < today,
            Charge.amount_paid < Charge.amount,
            _not_deposit(),
        )
    )
    # Deposits EXPECTED = obligation across all active leases. Once a lease is
    # terminated the deposit is assumed refunded / settled, so terminated
    # leases don't count.
    deposits_expected_q = (
        db.query(func.coalesce(func.sum(Lease.deposit_amount), 0))
        .filter(
            Lease.organization_id == org_id,
            Lease.status == "active",
        )
    )
    # Deposits COLLECTED = sum of deposit-typed payments on ACTIVE leases.
    # Scoping to active leases matches deposits_expected — if a lease is
    # terminated we consider its deposit no longer held (refunded).
    deposits_collected_q = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .join(Lease, Lease.id == Payment.lease_id)
        .filter(
            Payment.organization_id == org_id,
            Payment.payment_type == "deposit",
            Lease.status == "active",
        )
    )

    if lease_ids is not None:
        expected_q = expected_q.filter(Lease.id.in_(lease_ids))
        collected_q = collected_q.filter(Payment.lease_id.in_(lease_ids))
        charged_q = charged_q.filter(Charge.lease_id.in_(lease_ids))
        overdue_q = overdue_q.filter(Charge.lease_id.in_(lease_ids))
        deposits_expected_q = deposits_expected_q.filter(Lease.id.in_(lease_ids))
        deposits_collected_q = deposits_collected_q.filter(Payment.lease_id.in_(lease_ids))

    expected_rent = expected_q.scalar()
    total_collected = collected_q.scalar()
    total_charged = charged_q.scalar()
    overdue_charges = overdue_q.scalar() or 0
    deposits_expected = float(deposits_expected_q.scalar())
    deposits_collected = float(deposits_collected_q.scalar())

    # Outstanding = sum of remaining balances across every unpaid charge
    # except deposits (rent + water + service/electricity/garbage). Fully
    # paid and cancelled/void charges are excluded. Scope mirrors the rest of the
    # summary (org-wide or the selected property's leases).
    outstanding_q = (
        db.query(
            func.coalesce(
                func.sum(
                    case(
                        (Charge.amount > Charge.amount_paid, Charge.amount - Charge.amount_paid),
                        else_=0,
                    )
                ),
                0,
            )
        )
        .filter(
            Charge.organization_id == org_id,
            Charge.status.notin_(["paid", "cancelled", "void", "voided"]),
            _not_deposit(),
        )
    )
    if property_ids is not None:
        outstanding_q = outstanding_q.filter(Charge.lease_id.in_(lease_ids))
    outstanding_balance = float(outstanding_q.scalar() or 0)
    unpaid_charges = (
        db.query(func.count(Charge.id))
        .filter(
            Charge.organization_id == org_id,
            Charge.amount_paid < Charge.amount,
            Charge.status.notin_(["paid", "cancelled", "void", "voided"]),
            _not_deposit(),
        )
        .scalar()
        or 0
    )
    if property_ids is not None:
        unpaid_charges = (
            db.query(func.count(Charge.id))
            .join(Lease, Lease.id == Charge.lease_id)
            .filter(
                Lease.id.in_(lease_ids),
                Charge.amount_paid < Charge.amount,
                Charge.status.notin_(["paid", "cancelled", "void", "voided"]),
                _not_deposit(),
            )
            .scalar()
            or 0
        )

    # Dec 2026: same monthly view as the landlord dashboard. Each entry carries
    # rent collected, deposit collected and total receipts for that month.
    monthly_rent_history = _monthly_rent_history(db, org_id, lease_ids, months)
    period = _period_totals(monthly_rent_history)
    current_month = monthly_rent_history[-1] if monthly_rent_history else {
        "expected": 0.0,
        "collected": 0.0,
        "deposits_collected": 0.0,
        "total_receipts": 0.0,
    }

    return {
        "total_collected": float(total_collected),
        "expected_rent": float(expected_rent),
        "outstanding_balance": outstanding_balance,
        "unpaid_charges": int(unpaid_charges),
        "overdue_charges": overdue_charges,
        "deposits_expected": deposits_expected,
        "deposits_collected": deposits_collected,
        # Legacy alias: some consumers (FinanceSummaryResponse schema, older
        # frontend bundles) still read `deposits_held`. It maps to the
        # expected figure, matching the pre-split behaviour of this endpoint.
        "deposits_held": deposits_expected,
        "collected_this_month": current_month["collected"],
        # Current-month figures kept for compatibility; the Property
        # Performance period figures below are window-aligned.
        "total_receipts_this_month": current_month["total_receipts"],
        "deposits_collected_this_month": current_month["deposits_collected"],
        "period_totals": period,
        "expected_rent_period": period["expected_rent"],
        "rent_collected_period": period["rent_collected"],
        "deposits_collected_period": period["deposits_collected"],
        "total_receipts_period": period["total_receipts"],
        "collection_gap_period": period["collection_gap"],
        "collection_rate_period": period["collection_rate"],
        "monthly_rent_history": monthly_rent_history,
    }


def get_finance_recent_payments(db: Session, org_id: str, limit: int = 10, property_ids=None) -> list:
    """Recent payments, org-wide or (for a scoped FINANCE user) restricted to
    leases in the given properties. Empty property list => []."""
    q = (
        db.query(Payment, Tenant.full_name)
        .join(Tenant, Tenant.id == Payment.tenant_id)
        .filter(Payment.organization_id == org_id)
    )

    if property_ids is not None:
        lease_ids = lease_ids_for_properties(db, property_ids)
        if not lease_ids:
            return []
        q = q.filter(Payment.lease_id.in_(lease_ids))

    rows = q.order_by(Payment.created_at.desc()).limit(limit).all()
    return [
        {
            "tenant_name": full_name,
            "amount": float(p.amount),
            "payment_date": p.payment_date.isoformat() if p.payment_date else None,
            "method": p.payment_method,
            "reference": p.reference,
            "payment_type": p.payment_type,
        }
        for p, full_name in rows
    ]


# ---------------------------------------------------------------------
# Owner / Landlord (organization-wide)
# ---------------------------------------------------------------------

def get_owner_summary(db: Session, org_id: str, property_id: str = None, months: int = 6) -> dict:
    """Organization-wide snapshot for the landlord dashboard: portfolio counts
    + money. The portfolio counts mirror the manager summary but span EVERY
    property in the org (not just assigned ones); the money block reuses
    get_finance_summary so the figures match the finance dashboard exactly,
    including the requested reporting window."""
    if property_id:
        # Narrow to a single property, validated to belong to this org.
        exists = (
            db.query(Property.id)
            .filter(Property.id == property_id, Property.organization_id == org_id)
            .first()
        )
        property_ids = [property_id] if exists else []
    else:
        property_ids = [
            r[0]
            for r in db.query(Property.id)
            .filter(Property.organization_id == org_id)
            .all()
        ]

    # ---- Money + monthly history (single source of truth) ----
    # One property selected: only its leases (an empty list means zeros).
    # All properties: org-wide.
    money = get_finance_summary(
        db, org_id, property_ids if property_id else None, months
    )
    monthly_rent_history = money["monthly_rent_history"]
    collected_this_month = money["collected_this_month"]
    period_totals = money["period_totals"]

    properties = len(property_ids)
    units = occupied_units = active_leases = tenants = 0

    if property_ids:
        units = (
            db.query(func.count(Unit.id))
            .filter(Unit.property_id.in_(property_ids), Unit.is_active == True)  # noqa: E712
            .scalar()
        ) or 0

        occupied_units = (
            db.query(func.count(func.distinct(Lease.unit_id)))
            .join(Unit, Unit.id == Lease.unit_id)
            .filter(Unit.property_id.in_(property_ids), Lease.status == "active")
            .scalar()
        ) or 0

        active_leases = (
            db.query(func.count(Lease.id))
            .join(Unit, Unit.id == Lease.unit_id)
            .filter(Unit.property_id.in_(property_ids), Lease.status == "active")
            .scalar()
        ) or 0

        tenants = (
            db.query(func.count(func.distinct(Lease.tenant_id)))
            .join(Unit, Unit.id == Lease.unit_id)
            .filter(Unit.property_id.in_(property_ids), Lease.status == "active")
            .scalar()
        ) or 0

    return {
        "properties": properties,
        "units": units,
        "occupied_units": occupied_units,
        "vacant_units": max(units - occupied_units, 0),
        "active_leases": active_leases,
        "tenants": tenants,
        "expected_rent": money["expected_rent"],
        "total_collected": money["total_collected"],
        "outstanding_balance": money["outstanding_balance"],
        "unpaid_charges": money["unpaid_charges"],
        "overdue_charges": money["overdue_charges"],
        "deposits_expected": money["deposits_expected"],
        "deposits_collected": money["deposits_collected"],
        # Legacy alias retained for older frontend bundles.
        "deposits_held": money["deposits_held"],
        # Current-month + window-aligned figures (Dashboard redesign D2).
        "collected_this_month": collected_this_month,
        "total_receipts_this_month": money["total_receipts_this_month"],
        "deposits_collected_this_month": money["deposits_collected_this_month"],
        "period_totals": period_totals,
        "expected_rent_period": period_totals["expected_rent"],
        "rent_collected_period": period_totals["rent_collected"],
        "deposits_collected_period": period_totals["deposits_collected"],
        "total_receipts_period": period_totals["total_receipts"],
        "collection_gap_period": period_totals["collection_gap"],
        "collection_rate_period": period_totals["collection_rate"],
        "monthly_rent_history": monthly_rent_history,
    }


# ---------------------------------------------------------------------
# Tenant
# ---------------------------------------------------------------------

def _resolve_tenant(db: Session, user_id: str, org_id: str) -> Tenant:
    """
    Find the tenant row linked to this login (tenants.user_id, added in
    migration b7f3c1e9a4d2). 404 if the account was never linked.
    """
    tenant = (
        db.query(Tenant)
        .filter(Tenant.user_id == user_id, Tenant.organization_id == org_id)
        .first()
    )
    if not tenant:
        raise HTTPException(
            status_code=404,
            detail="No tenant record is linked to this account.",
        )
    return tenant


def _tenant_lease_ids(db: Session, tenant_id: str) -> list:
    return [r[0] for r in db.query(Lease.id).filter(Lease.tenant_id == tenant_id).all()]


def get_tenant_dashboard(db: Session, user_id: str, org_id: str) -> dict:
    tenant = _resolve_tenant(db, user_id, org_id)

    # All of this tenant's leases, each joined to its unit + property so the
    # portal can show "Property · Unit" per lease. Multi-lease is supported:
    # a tenant may hold leases across several properties.
    rows = (
        db.query(Lease, Unit, Property)
        .outerjoin(Unit, Unit.id == Lease.unit_id)
        .outerjoin(Property, Property.id == Unit.property_id)
        .filter(Lease.tenant_id == tenant.id)
        .all()
    )

    # Order: active leases first, newest start date first within each group.
    def _rank(row):
        lease = row[0]
        active_first = 0 if lease.status == "active" else 1
        start_ord = lease.start_date.toordinal() if lease.start_date else 0
        return (active_first, -start_ord)

    rows = sorted(rows, key=_rank)

    lease_ids = [lease.id for lease, _unit, _prop in rows]

    # Per-lease sums in two grouped queries (no N+1). Each lease shows its own
    # balance, and the aggregate is simply the sum of the parts.
    charge_sums: dict = {}
    payment_sums: dict = {}
    if lease_ids:
        charge_sums = {
            lid: float(total)
            for lid, total in (
                db.query(Charge.lease_id, func.coalesce(func.sum(Charge.amount), 0))
                .filter(Charge.lease_id.in_(lease_ids))
                .group_by(Charge.lease_id)
                .all()
            )
        }
        payment_sums = {
            lid: float(total)
            for lid, total in (
                db.query(Payment.lease_id, func.coalesce(func.sum(Payment.amount), 0))
                .filter(Payment.lease_id.in_(lease_ids))
                .group_by(Payment.lease_id)
                .all()
            )
        }

    leases = []
    for lease, unit, prop in rows:
        l_charges = charge_sums.get(lease.id, 0.0)
        l_payments = payment_sums.get(lease.id, 0.0)
        l_balance = round(l_charges - l_payments, 2)
        leases.append({
            "id": lease.id,
            "status": lease.status,
            "start_date": lease.start_date.isoformat() if lease.start_date else None,
            "end_date": lease.end_date.isoformat() if lease.end_date else None,
            "rent_amount": float(lease.rent_amount) if lease.rent_amount is not None else None,
            "property_id": prop.id if prop else None,
            "property_name": prop.name if prop else None,
            "unit_name": unit.name if unit else None,
            "balance": l_balance,
            "amount_owed": l_balance if l_balance > 0 else 0.0,
            "credit": -l_balance if l_balance < 0 else 0.0,
        })

    # Aggregate account standing across every lease (the top-line figure).
    total_charges = round(sum(charge_sums.values()), 2)
    total_payments = round(sum(payment_sums.values()), 2)
    balance = round(total_charges - total_payments, 2)
    amount_owed = balance if balance > 0 else 0.0
    credit = -balance if balance < 0 else 0.0

    # Primary lease/unit = first after sorting (newest active). Kept as scalar
    # fields for backward compatibility with the existing Dashboard page.
    primary_lease, primary_unit, _primary_prop = rows[0] if rows else (None, None, None)

    return {
        "tenant": {
            "id": tenant.id,
            "full_name": tenant.full_name,
            "email": tenant.email,
            "phone": tenant.phone,
        },
        "unit": (
            {
                "id": primary_unit.id,
                "name": primary_unit.name,
                "rent_amount": float(primary_unit.rent_amount) if primary_unit.rent_amount is not None else None,
            }
            if primary_unit else None
        ),
        "lease": (
            {
                "id": primary_lease.id,
                "status": primary_lease.status,
                "start_date": primary_lease.start_date.isoformat() if primary_lease.start_date else None,
                "end_date": primary_lease.end_date.isoformat() if primary_lease.end_date else None,
                "rent_amount": float(primary_lease.rent_amount) if primary_lease.rent_amount is not None else None,
            }
            if primary_lease else None
        ),
        "balance": balance,
        "amount_owed": amount_owed,
        "credit": credit,
        "leases": leases,
    }


def get_tenant_payments(db: Session, user_id: str, org_id: str) -> list:
    tenant = _resolve_tenant(db, user_id, org_id)
    rows = (
        db.query(Payment, Property.id, Property.name, Unit.name)
        .join(Lease, Lease.id == Payment.lease_id)
        .outerjoin(Unit, Unit.id == Lease.unit_id)
        .outerjoin(Property, Property.id == Unit.property_id)
        .filter(Payment.tenant_id == tenant.id)
        .order_by(Payment.payment_date.desc())
        .all()
    )
    return [
        {
            "date": p.payment_date.isoformat() if p.payment_date else None,
            "reference": p.reference,
            "amount": float(p.amount),
            "method": p.payment_method,
            "payment_type": p.payment_type,
            "lease_id": p.lease_id,
            "property_id": pid,
            "property_name": pname,
            "unit_name": uname,
        }
        for p, pid, pname, uname in rows
    ]


def get_tenant_charges(db: Session, user_id: str, org_id: str) -> list:
    tenant = _resolve_tenant(db, user_id, org_id)
    lease_ids = _tenant_lease_ids(db, tenant.id)
    if not lease_ids:
        return []
    rows = (
        db.query(Charge, Property.id, Property.name, Unit.name)
        .join(Lease, Lease.id == Charge.lease_id)
        .outerjoin(Unit, Unit.id == Lease.unit_id)
        .outerjoin(Property, Property.id == Unit.property_id)
        .filter(Charge.lease_id.in_(lease_ids))
        .order_by(Charge.billing_month.desc())
        .all()
    )
    return [
        {
            "month": c.billing_month.isoformat() if c.billing_month else None,
            "amount": float(c.amount),
            "amount_paid": float(c.amount_paid or 0),
            "balance": float(c.amount) - float(c.amount_paid or 0),
            "status": c.status,
            "charge_type": c.charge_type,
            "due_date": c.due_date.isoformat() if c.due_date else None,
            "lease_id": c.lease_id,
            "property_id": pid,
            "property_name": pname,
            "unit_name": uname,
        }
        for c, pid, pname, uname in rows
    ]


def _parse_photo_urls(raw):
    """Inspection photo URLs are stored as a JSON string array."""
    try:
        return json.loads(raw) if raw else []
    except (json.JSONDecodeError, TypeError):
        return []


def get_tenant_inspections(db: Session, user_id: str, org_id: str) -> list:
    """Read-only move-in / move-out inspection records for the tenant's own
    leases (multi-lease aware). Excludes internal notes and inspector identity:
    the tenant sees the checklist items, conditions, comments, photos, and (for
    move-out) any deposit deductions."""
    tenant = _resolve_tenant(db, user_id, org_id)
    lease_ids = _tenant_lease_ids(db, tenant.id)
    if not lease_ids:
        return []

    rows = (
        db.query(LeaseInspection, Unit, Property)
        .join(Lease, Lease.id == LeaseInspection.lease_id)
        .outerjoin(Unit, Unit.id == Lease.unit_id)
        .outerjoin(Property, Property.id == Unit.property_id)
        .filter(LeaseInspection.lease_id.in_(lease_ids))
        .order_by(LeaseInspection.created_at.desc())
        .all()
    )

    result = []
    for insp, unit, prop in rows:
        items = (
            db.query(InspectionItem)
            .filter(InspectionItem.inspection_id == insp.id)
            .order_by(InspectionItem.sort_order.asc())
            .all()
        )
        result.append({
            "id": insp.id,
            "lease_id": insp.lease_id,
            "inspection_type": insp.inspection_type,
            "inspection_date": insp.inspection_date.isoformat() if insp.inspection_date else None,
            "status": insp.status,
            "property_id": prop.id if prop else None,
            "property_name": prop.name if prop else None,
            "unit_name": unit.name if unit else None,
            "tenant_signed_name": insp.tenant_signed_name,
            "tenant_signed_at": insp.tenant_signed_at.isoformat() if insp.tenant_signed_at else None,
            "total_deduction_amount": float(insp.total_deduction_amount) if insp.total_deduction_amount else 0,
            "items": [
                {
                    "id": it.id,
                    "item_name": it.item_name,
                    "condition": it.condition,
                    "comments": it.comments,
                    "photo_urls": _parse_photo_urls(it.photo_urls),
                    "deduction_amount": float(it.deduction_amount) if it.deduction_amount else 0,
                }
                for it in items
            ],
        })
    return result
