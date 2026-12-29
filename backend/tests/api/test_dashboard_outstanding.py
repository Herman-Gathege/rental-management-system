"""Regression tests for the dashboard Outstanding KPI.

Outstanding must equal the sum of remaining balances (amount - amount_paid)
across every unpaid charge — pending, partial, overdue and other unpaid
statuses — excluding fully paid / cancelled / void charges, across every
selected property scope.

Item 12 (Dec 2026): every charge type counts (rent, water, garbage,
electricity, service charge) EXCEPT deposits, for the outstanding balance,
the unpaid count and the overdue count.
"""
import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.services.dashboard_service import get_owner_summary
from app.models.charge import Charge
from app.models.property import Property
from app.models.unit import Unit
from app.models.tenant import Tenant
from app.models.lease import Lease
from app.models.organization import Organization
from app.models.role import Role
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.core.roles import LANDLORD


def _make_charge(db, org_id, lease_id, amount, amount_paid, status, charge_type="rent"):
    c = Charge(
        id=str(uuid.uuid4()),
        organization_id=org_id,
        lease_id=lease_id,
        amount=amount,
        amount_paid=amount_paid,
        charge_type=charge_type,
        due_date=date(2026, 12, 1),
        billing_month=date(2026, 12, 1),
        status=status,
    )
    db.add(c)
    return c


def _setup(db: Session):
    org = Organization(id=str(uuid.uuid4()), name="Test Org", owner_id=str(uuid.uuid4()))
    db.add(org)
    role = Role(id=str(uuid.uuid4()), name=LANDLORD)
    db.add(role)
    db.flush()
    user = User(id=str(uuid.uuid4()), email="landlord@test.com", full_name="Landlord", password_hash="x")
    db.add(user)
    db.add(OrganizationMember(id=str(uuid.uuid4()), user_id=user.id, organization_id=org.id, role_id=role.id))
    db.flush()

    prop = Property(id=str(uuid.uuid4()), organization_id=org.id, name="P", address="A", city="Nairobi", country="KE")
    db.add(prop)
    db.flush()
    unit = Unit(id=str(uuid.uuid4()), property_id=prop.id, name="A1", rent_amount=25000, is_active=True)
    db.add(unit)
    db.flush()
    tenant = Tenant(id=str(uuid.uuid4()), organization_id=org.id, full_name="T", phone="+254725123456")
    db.add(tenant)
    db.flush()
    lease = Lease(id=str(uuid.uuid4()), organization_id=org.id, unit_id=unit.id, tenant_id=tenant.id,
                  start_date=date(2026, 1, 1), end_date=None, rent_amount=25000, status="active")
    db.add(lease)
    db.flush()
    return org.id, prop.id, lease.id


def test_outstanding_includes_pending_and_partial_charges(db: Session):
    org_id, prop_id, lease_id = _setup(db)

    # Pending rent 12,000 / paid 0
    _make_charge(db, org_id, lease_id, 12000, 0, "pending")
    # Overdue rent 12,000 / 0
    _make_charge(db, org_id, lease_id, 12000, 0, "overdue")
    # Overdue electricity 100 / 0
    _make_charge(db, org_id, lease_id, 100, 0, "overdue")
    # Overdue garbage 100 / 0
    _make_charge(db, org_id, lease_id, 100, 0, "overdue")
    # Partially paid rent 5,000 / 2,000 -> remaining 3,000
    _make_charge(db, org_id, lease_id, 5000, 2000, "partial")
    # Fully paid rent 12,000 / 12,000 -> excluded
    _make_charge(db, org_id, lease_id, 12000, 12000, "paid")
    # Cancelled charge -> excluded
    _make_charge(db, org_id, lease_id, 7000, 0, "cancelled")
    db.flush()

    summary = get_owner_summary(db, org_id)
    # 12000 + 12000 + 100 + 100 + 3000 = 27200
    assert summary["outstanding_balance"] == 27200.0


def test_outstanding_matches_reported_full_dataset(db: Session):
    org_id, prop_id, lease_id = _setup(db)
    rows = [
        (12000, 0, "pending", "deposit"),
        (12000, 12000, "paid", "deposit"),
        (10000, 10000, "paid", "deposit"),
        (12000, 0, "overdue", "rent"),
        (100, 0, "overdue", "service"),
        (100, 0, "overdue", "electricity"),
        (100, 0, "overdue", "garbage"),
        (12000, 0, "overdue", "rent"),
        (120, 0, "overdue", "garbage"),
        (10000, 0, "overdue", "rent"),
    ]
    for amount, paid, status, ctype in rows:
        _make_charge(db, org_id, lease_id, amount, paid, status).charge_type = ctype
    db.flush()

    summary = get_owner_summary(db, org_id)
    # Item 12: deposits excluded. Remaining non-deposit balances:
    # 12000 + 100 + 100 + 100 + 12000 + 120 + 10000 = 34420
    assert summary["outstanding_balance"] == 34420.0
    # 7 non-deposit charges, all unpaid.
    assert summary["unpaid_charges"] == 7
    # Overdue counts every non-deposit type: 3 rent + service + electricity
    # + 2 garbage = 7 (the unpaid deposit is left out).
    assert summary["overdue_charges"] == 7


def test_water_charge_in_outstanding_balance(db: Session):
    """Item 12: an unpaid water charge shows in the Outstanding KPI; the
    unpaid deposit does not."""
    org_id, prop_id, lease_id = _setup(db)
    _make_charge(db, org_id, lease_id, 25000, 25000, "paid", "rent")
    _make_charge(db, org_id, lease_id, 1500, 0, "pending", "water")
    _make_charge(db, org_id, lease_id, 800, 300, "partial", "water")
    _make_charge(db, org_id, lease_id, 10000, 0, "pending", "deposit")
    db.flush()

    summary = get_owner_summary(db, org_id)
    assert summary["outstanding_balance"] == 2000.0  # 1500 + 500
    assert summary["unpaid_charges"] == 2
    # Same figure when the property is selected.
    assert get_owner_summary(db, org_id, prop_id)["outstanding_balance"] == 2000.0


def test_outstanding_scopes_to_property(db: Session):
    org_id, prop_id, lease_id = _setup(db)
    _make_charge(db, org_id, lease_id, 12000, 0, "overdue")
    db.flush()

    # All properties
    assert get_owner_summary(db, org_id)["outstanding_balance"] == 12000.0
    # Individual property
    assert get_owner_summary(db, org_id, prop_id)["outstanding_balance"] == 12000.0
