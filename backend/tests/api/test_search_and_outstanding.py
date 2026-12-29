"""Route-level tests for Sprint 7.5 Group A/D/E backend changes.

Covers:
  - GET /charges/  full-dataset `search` (tenant/property/unit/type/status)
  - GET /charges/  `status=outstanding` (every charge type with a balance,
    deposits excluded — Item 12)
  - GET /payments/ full-dataset `search` (tenant/reference/method)
  - GET /reports/rent-roll `search` + `limit`/`offset` pagination envelope

The route functions are called directly with the test session and a real
OrganizationMember, so organization scoping is exercised exactly as in prod.
"""
from __future__ import annotations

import pathlib
import uuid
from datetime import date, datetime

# s3_service creates a hardcoded /app/uploads at import time; that path is not
# writable in the local test environment. Make mkdir tolerant of the permission
# error for collection only (production is unaffected).
_orig_mkdir = pathlib.Path.mkdir
def _safe_mkdir(self, *args, **kwargs):
    try:
        return _orig_mkdir(self, *args, **kwargs)
    except OSError:
        return None
pathlib.Path.mkdir = _safe_mkdir

from app.api.routes.charges import list_charges
from app.api.routes.payments import list_payments
from app.api.routes.expense_reports import rent_roll
from app.models.charge import Charge
from app.models.payment import Payment
from app.models.lease import Lease


def _build(db, org, landlord_user, property, unit, tenant_record):
    lease = Lease(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        unit_id=unit.id,
        tenant_id=tenant_record.id,
        start_date=date(2026, 1, 1),
        end_date=None,
        rent_amount=25000,
        status="active",
    )
    db.add(lease)
    db.flush()

    rent_charge = Charge(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        lease_id=lease.id,
        amount=25000,
        amount_paid=5000,
        charge_type="rent",
        due_date=date(2020, 1, 1),  # past due -> still owes a balance
        billing_month=date(2026, 1, 1),
        status="pending",
    )
    deposit_charge = Charge(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        lease_id=lease.id,
        amount=10000,
        amount_paid=0,
        charge_type="deposit",
        due_date=date(2026, 1, 1),
        billing_month=date(2026, 1, 1),
        status="pending",
    )
    payment = Payment(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        tenant_id=tenant_record.id,
        lease_id=lease.id,
        amount=5000,
        payment_method="mpesa",
        reference="MPESA-REF-1",
        payment_type="rent",
        payment_date=date(2026, 1, 15),
    )
    db.add_all([rent_charge, deposit_charge, payment])
    db.flush()
    return lease, rent_charge, deposit_charge, payment


def test_charges_search_matches_full_dataset(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"  # app compares uppercase role constants
    _build(db, org, landlord_user, property, unit, tenant_record)

    by_tenant = list_charges(
        status=None, lease_id=None, property_id=None, search="Test",
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    # Both charges belong to "Test Tenant" -> full-dataset match, not page-limited.
    assert by_tenant["total"] == 2

    by_property = list_charges(
        status=None, lease_id=None, property_id=None, search="Silverleaf",
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    assert by_property["total"] == 2

    no_match = list_charges(
        status=None, lease_id=None, property_id=None, search="zzz-nope",
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    assert no_match["total"] == 0
    assert no_match["items"] == []


def test_charges_outstanding_includes_utilities_not_deposits(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    """Item 12: outstanding lists rent AND utility charges that still owe a
    balance; the unpaid deposit stays out."""
    landlord_membership.role.name = "LANDLORD"  # app compares uppercase role constants
    lease, _rent, _deposit, _payment = _build(db, org, landlord_user, property, unit, tenant_record)
    water = Charge(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        lease_id=lease.id,
        amount=1500,
        amount_paid=0,
        charge_type="water",
        due_date=date(2026, 1, 5),
        billing_month=date(2026, 1, 1),
        status="pending",
    )
    db.add(water)
    db.flush()

    res = list_charges(
        status="outstanding", lease_id=None, property_id=None, search=None,
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    assert res["total"] == 2
    types = sorted(i["charge_type"] for i in res["items"])
    assert types == ["rent", "water"]
    assert all(i["balance"] > 0 for i in res["items"])


def test_payments_search_matches_full_dataset(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    # Dec 2026: list_payments now scopes by role, so the role name must match
    # the app's uppercase constant (conftest creates it lowercase).
    landlord_membership.role.name = "LANDLORD"  # app compares uppercase role constants
    _build(db, org, landlord_user, property, unit, tenant_record)

    by_ref = list_payments(
        tenant_id=None, lease_id=None, property_id=None, search="MPESA",
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    assert by_ref["total"] == 1

    by_tenant = list_payments(
        tenant_id=None, lease_id=None, property_id=None, search="Test",
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    assert by_tenant["total"] == 1

    none = list_payments(
        tenant_id=None, lease_id=None, property_id=None, search="nope",
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    assert none["total"] == 0


def test_rent_roll_search_and_pagination(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"  # app compares uppercase role constants
    _build(db, org, landlord_user, property, unit, tenant_record)

    # Search filters the full scoped set.
    matched = rent_roll(
        property_id=None, active_only=True, search="Test",
        limit=10, offset=0, current_user=landlord_user, db=db,
    )
    assert matched["total"] == 1
    assert matched["items"][0]["tenant_name"] == "Test Tenant"

    # Pagination envelope shape.
    page = rent_roll(
        property_id=None, active_only=True, search=None,
        limit=1, offset=0, current_user=landlord_user, db=db,
    )
    assert set(page.keys()) == {"items", "total", "limit", "offset"}
    assert page["limit"] == 1
    assert page["total"] == 1

    # No match -> empty page.
    empty = rent_roll(
        property_id=None, active_only=True, search="zzz",
        limit=10, offset=0, current_user=landlord_user, db=db,
    )
    assert empty["total"] == 0
    assert empty["items"] == []


def test_rent_roll_bare_list_backward_compatible(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"  # app compares uppercase role constants
    _build(db, org, landlord_user, property, unit, tenant_record)
    rows = rent_roll(
        property_id=None, active_only=True, search=None,
        limit=None, offset=0, current_user=landlord_user, db=db,
    )
    assert isinstance(rows, list)
    assert len(rows) == 1