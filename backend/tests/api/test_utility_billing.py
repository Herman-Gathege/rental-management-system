"""Backend tests for utility billing charge generation (D14.3).

Calls generate_monthly_charges directly with a test session, following
the pattern in test_payment_charge_edit.py / test_dashboard_monthly.py.
"""
import uuid
import pytest
from datetime import date
from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.api.routes.charges import generate_monthly_charges
from app.models.charge import Charge
from app.models.organization import Organization
from app.models.role import Role
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.models.tenant import Tenant
from app.models.lease import Lease
from app.core.roles import LANDLORD


# ─── Fixtures ──────────────────────────────────────────────────────────────

@pytest.fixture
def test_org(db: Session):
    org = Organization(id=str(uuid.uuid4()), name="Test Org", owner_id=str(uuid.uuid4()))
    db.add(org)
    db.flush()
    return org


@pytest.fixture
def landlord_role(db: Session):
    role = Role(id=str(uuid.uuid4()), name=LANDLORD)
    db.add(role)
    db.flush()
    return role


@pytest.fixture
def landlord_user(db: Session, test_org, landlord_role):
    user = User(id=str(uuid.uuid4()), email="landlord@test.com", full_name="Landlord", password_hash="test-hash")
    db.add(user)
    member = OrganizationMember(
        id=str(uuid.uuid4()),
        user_id=user.id,
        organization_id=test_org.id,
        role_id=landlord_role.id,
    )
    db.add(member)
    db.flush()
    return user, member


@pytest.fixture
def test_tenant(db: Session, test_org):
    tenant = Tenant(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        full_name="Test Tenant",
        phone="+254725123456",
        alternative_phone=None,
        email=None,
        id_number=None,
        user_id=None,
    )
    db.add(tenant)
    db.flush()
    return tenant


@pytest.fixture
def test_lease(db: Session, test_org, test_tenant):
    lease = Lease(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        unit_id=str(uuid.uuid4()),
        tenant_id=test_tenant.id,
        start_date=date(2026, 1, 1),
        end_date=None,
        rent_amount=25000,
        status="active",
    )
    db.add(lease)
    db.flush()
    return lease


def _generate(db: Session, user, membership, billing_date: date = None):
    return generate_monthly_charges(
        background_tasks=BackgroundTasks(),
        billing_date=billing_date,
        current_user=user,
        db=db,
    )


def _charges_for_lease(db: Session, lease_id: str, billing_month: date = None):
    q = db.query(Charge).filter(Charge.lease_id == lease_id)
    if billing_month is not None:
        q = q.filter(Charge.billing_month == billing_month)
    return q.all()


# ─── Tests ─────────────────────────────────────────────────────────────────

def test_water_charge_calculation(db: Session, test_org, landlord_user, test_tenant, test_lease):
    user, membership = landlord_user
    today = date.today()
    billing_month = today.replace(day=1)

    # Configure water metered billing on the lease.
    test_lease.water_per_unit_rate = 100.0
    test_lease.water_previous_reading = 10.0
    test_lease.water_current_reading = 25.0
    db.flush()

    result = _generate(db, user, membership, billing_date=today)

    # Rent + water charge should exist (1 rent + 1 water = 2 charges).
    charges = _charges_for_lease(db, test_lease.id, billing_month)
    by_type = {c.charge_type: c for c in charges}
    assert "rent" in by_type
    assert "water" in by_type
    assert by_type["water"].amount == 1500.0  # (25 - 10) * 100

    # Readings advanced: previous = current, last_read_at set.
    db.refresh(test_lease)
    assert test_lease.water_previous_reading == 25.0
    assert test_lease.water_last_read_at == today


def test_flat_charges_created(db: Session, test_org, landlord_user, test_tenant, test_lease):
    user, membership = landlord_user
    today = date.today()
    billing_month = today.replace(day=1)

    test_lease.garbage_monthly = 500.0
    test_lease.electricity_monthly = 800.0
    test_lease.service_charge_monthly = 300.0
    db.flush()

    result = _generate(db, user, membership, billing_date=today)

    charges = _charges_for_lease(db, test_lease.id, billing_month)
    by_type = {c.charge_type: c for c in charges}
    assert by_type["garbage"].amount == 500.0
    assert by_type["electricity"].amount == 800.0
    assert by_type["service_charge"].amount == 300.0
    # No water charge (no readings configured).
    assert "water" not in by_type


def test_water_skipped_when_no_readings(db: Session, test_org, landlord_user, test_tenant, test_lease):
    user, membership = landlord_user
    today = date.today()
    billing_month = today.replace(day=1)

    # Rate set but no readings → no water charge.
    test_lease.water_per_unit_rate = 100.0
    test_lease.water_previous_reading = None
    test_lease.water_current_reading = None
    db.flush()

    result = _generate(db, user, membership, billing_date=today)

    charges = _charges_for_lease(db, test_lease.id, billing_month)
    by_type = {c.charge_type: c for c in charges}
    assert "rent" in by_type
    assert "water" not in by_type
