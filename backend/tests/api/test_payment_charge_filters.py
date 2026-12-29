# backend/tests/api/test_payment_charge_filters.py
"""Items D + E (Dec 2026): server-side filters on the payments and charges
lists — payment method / type, and date ranges — composed with pagination."""
import uuid
from datetime import date

from app.api.routes.payments import list_payments
from app.api.routes.charges import list_charges
from app.models.charge import Charge
from app.models.lease import Lease
from app.models.payment import Payment


def _lease(db, org, unit, tenant_record):
    lease = Lease(
        id=str(uuid.uuid4()), organization_id=org.id, unit_id=unit.id,
        tenant_id=tenant_record.id, start_date=date(2026, 1, 1), end_date=None,
        rent_amount=20000, status="active",
    )
    db.add(lease)
    db.flush()
    return lease


def _pay(db, org, lease, tenant_record, amount, method, ptype, when, ref):
    db.add(Payment(
        id=str(uuid.uuid4()), organization_id=org.id, tenant_id=tenant_record.id,
        lease_id=lease.id, amount=amount, payment_method=method,
        payment_type=ptype, payment_date=when, reference=ref,
    ))


def _list(user, db, **kw):
    return list_payments(
        tenant_id=None, lease_id=None, property_id=None, search=None,
        limit=25, offset=0, current_user=user, db=db, **kw,
    )


def test_payment_filters(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"
    lease = _lease(db, org, unit, tenant_record)
    _pay(db, org, lease, tenant_record, 20000, "mpesa", "rent", date(2026, 3, 5), "R1")
    _pay(db, org, lease, tenant_record, 10000, "bank", "deposit", date(2026, 1, 2), "D1")
    _pay(db, org, lease, tenant_record, 20000, "cash", "rent", date(2026, 4, 5), "R2")
    db.flush()

    assert _list(landlord_user, db)["total"] == 3
    assert _list(landlord_user, db, payment_method="mpesa")["total"] == 1
    assert _list(landlord_user, db, payment_type="deposit")["total"] == 1
    assert _list(landlord_user, db, payment_type="rent")["total"] == 2
    ranged = _list(landlord_user, db, from_date=date(2026, 3, 1), to_date=date(2026, 3, 31))
    assert ranged["total"] == 1
    assert ranged["items"][0]["reference"] == "R1"
    # Inclusive edges.
    assert _list(landlord_user, db, from_date=date(2026, 4, 5))["total"] == 1
    assert _list(landlord_user, db, to_date=date(2026, 1, 2))["total"] == 1


def test_charge_due_date_filter(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"
    lease = _lease(db, org, unit, tenant_record)
    for month in (1, 2, 3):
        db.add(Charge(
            id=str(uuid.uuid4()), organization_id=org.id, lease_id=lease.id,
            amount=20000, amount_paid=0, charge_type="rent",
            due_date=date(2026, month, 5), billing_month=date(2026, month, 1),
            status="pending",
        ))
    db.flush()

    res = list_charges(
        status=None, lease_id=None, property_id=None, search=None,
        limit=25, offset=0, current_user=landlord_user, db=db,
        from_date=date(2026, 2, 1), to_date=date(2026, 3, 31),
    )
    assert res["total"] == 2
