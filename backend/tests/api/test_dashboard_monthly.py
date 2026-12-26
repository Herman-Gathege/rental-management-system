"""Backend tests for collected_this_month + monthly_rent_history on
GET /dashboard/owner/summary (Phase B / Dashboard redesign D2).

Calls get_owner_summary directly with a test session, following the
pattern in test_payment_charge_edit.py / test_search_and_outstanding.py.
"""
import uuid
import pytest
from datetime import date, timedelta
from sqlalchemy.orm import Session

from app.services.dashboard_service import get_owner_summary
from app.models.charge import Charge
from app.models.payment import Payment
from app.models.property import Property
from app.models.unit import Unit
from app.models.tenant import Tenant
from app.models.lease import Lease
from app.models.organization import Organization
from app.models.role import Role
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.core.roles import LANDLORD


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
    return user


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
def test_property(db: Session, test_org):
    prop = Property(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        name="Silverleaf Apartments",
        address="123 Riverside Drive",
        city="Nairobi",
        country="Kenya",
    )
    db.add(prop)
    db.flush()
    return prop


@pytest.fixture
def test_unit(db: Session, test_org, test_property):
    unit = Unit(
        id=str(uuid.uuid4()),
        property_id=test_property.id,
        name="A1",
        rent_amount=25000,
        is_active=True,
    )
    db.add(unit)
    db.flush()
    return unit


@pytest.fixture
def test_lease(db: Session, test_org, test_tenant, test_unit):
    lease = Lease(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        unit_id=test_unit.id,
        tenant_id=test_tenant.id,
        start_date=date(2026, 1, 1),
        end_date=None,
        rent_amount=25000,
        status="active",
    )
    db.add(lease)
    db.flush()
    return lease


# ─── Helper ──────────────────────────────────────────────────────────────────

def _call_summary(db: Session, org_id: str, property_id: str = None) -> dict:
    # owner_summary enforces LANDLORD via the route; call the service directly
    # so we don't need to construct a full request context / JWT.
    from app.services.dashboard_service import get_owner_summary
    return get_owner_summary(db, org_id, property_id)


def _first_of_month(d: date) -> date:
    return d.replace(day=1)


# ─── Tests ───────────────────────────────────────────────────────────────────

def test_collected_this_month_includes_current_month_payment(
    db: Session, test_org, test_lease
):
    today = date.today()
    payment = Payment(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        tenant_id=test_lease.tenant_id,
        lease_id=test_lease.id,
        amount=10000,
        payment_method="mpesa",
        reference="REF",
        payment_date=today,
        payment_type="rent",
    )
    db.add(payment)
    db.flush()

    summary = _call_summary(db, test_org.id)
    assert summary["collected_this_month"] == 10000.0


def test_collected_this_month_excludes_last_month_payment(
    db: Session, test_org, test_lease
):
    today = date.today()
    last_month = _first_of_month(today) - timedelta(days=1)
    payment = Payment(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        tenant_id=test_lease.tenant_id,
        lease_id=test_lease.id,
        amount=5000,
        payment_method="mpesa",
        reference="REF",
        payment_date=last_month,
        payment_type="rent",
    )
    db.add(payment)
    db.flush()

    summary = _call_summary(db, test_org.id)
    assert summary["collected_this_month"] == 0.0


def test_collected_this_month_excludes_deposit_payments(
    db: Session, test_org, test_lease
):
    today = date.today()
    deposit = Payment(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        tenant_id=test_lease.tenant_id,
        lease_id=test_lease.id,
        amount=20000,
        payment_method="mpesa",
        reference="DEP",
        payment_date=today,
        payment_type="deposit",
    )
    db.add(deposit)
    db.flush()

    summary = _call_summary(db, test_org.id)
    assert summary["collected_this_month"] == 0.0
    assert summary["total_receipts_this_month"] == 20000.0


def test_monthly_rent_history_shape(db: Session, test_org, test_lease):
    summary = _call_summary(db, test_org.id)

    history = summary["monthly_rent_history"]
    assert len(history) == 6

    today = date.today()
    expected_last = f"{today.year:04d}-{today.month:02d}"

    for entry in history:
        assert set(entry.keys()) == {
            "month",
            "expected",
            "collected",
            "deposits_collected",
            "total_receipts",
        }
        assert isinstance(entry["month"], str)
        assert isinstance(entry["expected"], float)
        assert isinstance(entry["collected"], float)
        assert isinstance(entry["deposits_collected"], float)
        assert isinstance(entry["total_receipts"], float)

    # Chronological order, oldest first, ending in current month.
    months = [e["month"] for e in history]
    assert months == sorted(months)
    assert months[-1] == expected_last


def test_monthly_rent_history_expected_from_charges(
    db: Session, test_org, test_lease
):
    today = date.today()
    charge = Charge(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        lease_id=test_lease.id,
        amount=25000,
        amount_paid=0,
        due_date=_first_of_month(today),
        billing_month=_first_of_month(today),
        status="pending",
        charge_type="rent",
    )
    db.add(charge)
    db.flush()

    summary = _call_summary(db, test_org.id)
    assert summary["monthly_rent_history"][-1]["expected"] == 25000.0


def test_monthly_rent_history_collected_from_payments(
    db: Session, test_org, test_lease
):
    today = date.today()
    payment = Payment(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        tenant_id=test_lease.tenant_id,
        lease_id=test_lease.id,
        amount=15000,
        payment_method="mpesa",
        reference="REF",
        payment_date=today,
        payment_type="rent",
    )
    db.add(payment)
    db.flush()

    summary = _call_summary(db, test_org.id)
    last = summary["monthly_rent_history"][-1]
    assert last["collected"] == 15000.0
    # collected_this_month is extracted from the same entry (single source of truth).
    assert summary["collected_this_month"] == last["collected"]


def test_property_scoped_summary(db: Session, test_org, test_tenant):
    today = date.today()

    # Property 1 + lease + payment this month.
    prop1 = Property(id=str(uuid.uuid4()), organization_id=test_org.id, name="Prop 1", address="a", city="n", country="Ke")
    db.add(prop1)
    unit1 = Unit(id=str(uuid.uuid4()), property_id=prop1.id, name="U1", rent_amount=25000, is_active=True)
    db.add(unit1)
    lease1 = Lease(id=str(uuid.uuid4()), organization_id=test_org.id, unit_id=unit1.id, tenant_id=test_tenant.id,
                   start_date=date(2026, 1, 1), rent_amount=25000, status="active")
    db.add(lease1)
    pay1 = Payment(id=str(uuid.uuid4()), organization_id=test_org.id, tenant_id=test_tenant.id, lease_id=lease1.id,
                   amount=10000, payment_method="mpesa", reference="P1", payment_date=today, payment_type="rent")
    db.add(pay1)

    # Property 2 + lease + payment this month (different amount).
    prop2 = Property(id=str(uuid.uuid4()), organization_id=test_org.id, name="Prop 2", address="b", city="n", country="Ke")
    db.add(prop2)
    unit2 = Unit(id=str(uuid.uuid4()), property_id=prop2.id, name="U2", rent_amount=30000, is_active=True)
    db.add(unit2)
    lease2 = Lease(id=str(uuid.uuid4()), organization_id=test_org.id, unit_id=unit2.id, tenant_id=test_tenant.id,
                   start_date=date(2026, 1, 1), rent_amount=30000, status="active")
    db.add(lease2)
    pay2 = Payment(id=str(uuid.uuid4()), organization_id=test_org.id, tenant_id=test_tenant.id, lease_id=lease2.id,
                   amount=40000, payment_method="mpesa", reference="P2", payment_date=today, payment_type="rent")
    db.add(pay2)

    db.flush()

    summary_all = _call_summary(db, test_org.id)
    summary_p1 = _call_summary(db, test_org.id, prop1.id)

    assert summary_all["collected_this_month"] == 50000.0
    assert summary_p1["collected_this_month"] == 10000.0

    assert summary_all["monthly_rent_history"][-1]["collected"] == 50000.0
    assert summary_p1["monthly_rent_history"][-1]["collected"] == 10000.0


def test_summary_unchanged_existing_fields(db: Session, test_org, test_lease):
    summary = _call_summary(db, test_org.id)

    for field in (
        "properties", "units", "occupied_units", "vacant_units",
        "active_leases", "tenants", "expected_rent", "total_collected",
        "outstanding_balance", "overdue_charges",
        "deposits_expected", "deposits_collected", "deposits_held",
    ):
        assert field in summary, f"existing field missing: {field}"

    # New fields present.
    assert "collected_this_month" in summary
    assert "monthly_rent_history" in summary
