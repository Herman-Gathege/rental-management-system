"""Property Performance: rent vs deposit receipts by reporting period.

Regression scenario (December dataset): two deposit payments (10,000 +
12,000) must be excluded from rent collected, included in deposits collected
and total receipts, and must not reduce the rent collection gap.
"""
import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.services.dashboard_service import get_owner_summary, get_finance_summary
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


def _month_start(periods_back: int) -> date:
    """First day of the month `periods_back` months ago (0 = current month)."""
    today = date.today()
    y = today.year
    m = today.month - periods_back
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1)


def _month_key(periods_back: int) -> str:
    d = _month_start(periods_back)
    return f"{d.year:04d}-{d.month:02d}"


def _org(db: Session):
    org = Organization(id=str(uuid.uuid4()), name="Test Org", owner_id=str(uuid.uuid4()))
    db.add(org)
    role = db.query(Role).filter(Role.name == LANDLORD).first()
    if role is None:
        role = Role(id=str(uuid.uuid4()), name=LANDLORD)
        db.add(role)
    db.flush()
    user = User(id=str(uuid.uuid4()), email=f"landlord-{org.id}@test.com", full_name="Landlord", password_hash="x")
    db.add(user)
    db.add(OrganizationMember(id=str(uuid.uuid4()), user_id=user.id, organization_id=org.id, role_id=role.id))
    db.flush()
    return org


def _property(db: Session, org: Organization, name: str, rent_amount: float):
    prop = Property(id=str(uuid.uuid4()), organization_id=org.id, name=name, address="A", city="Nairobi", country="KE")
    db.add(prop)
    db.flush()
    unit = Unit(id=str(uuid.uuid4()), property_id=prop.id, name="A1", rent_amount=rent_amount, is_active=True)
    db.add(unit)
    db.flush()
    tenant = Tenant(id=str(uuid.uuid4()), organization_id=org.id, full_name=f"Tenant {name}", phone=f"+2547{uuid.uuid4().int % 100000000:08d}")
    db.add(tenant)
    db.flush()
    return prop, unit, tenant


def _lease(db: Session, org: Organization, unit, tenant, rent_amount: float, start: date):
    lease = Lease(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        unit_id=unit.id,
        tenant_id=tenant.id,
        start_date=start,
        end_date=None,
        rent_amount=rent_amount,
        status="active",
    )
    db.add(lease)
    db.flush()
    return lease


def _pay(db: Session, org: Organization, lease, tenant, amount: float, ptype: str, day: date):
    p = Payment(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        tenant_id=tenant.id,
        lease_id=lease.id,
        amount=amount,
        payment_method="mpesa",
        reference="REF",
        payment_date=day,
        payment_type=ptype,
    )
    db.add(p)


def _deposit_pair(db: Session, org: Organization, lease_a, tenant_a, lease_b, tenant_b, day: date):
    """The December regression dataset: 10,000 + 12,000 in deposits."""
    _pay(db, org, lease_a, tenant_a, 10000, "deposit", day)
    _pay(db, org, lease_b, tenant_b, 12000, "deposit", day)


def test_december_regression_rent_zero_deposits_total_receipts(db: Session):
    org = _org(db)
    prop_a, unit_a, tenant_a = _property(db, org, "Hunter Court", 17000)
    prop_b, unit_b, tenant_b = _property(db, org, "Tumakai House", 17000)
    lease_a = _lease(db, org, unit_a, tenant_a, 17000, _month_start(0))
    lease_b = _lease(db, org, unit_b, tenant_b, 17000, _month_start(0))
    _deposit_pair(db, org, lease_a, tenant_a, lease_b, tenant_b, date.today())

    summary = get_owner_summary(db, org.id)
    last = summary["monthly_rent_history"][-1]
    assert last["month"] == _month_key(0)
    assert last["expected"] == 34000.0
    assert last["collected"] == 0.0
    assert last["deposits_collected"] == 22000.0
    assert last["total_receipts"] == 22000.0

    period = summary["period_totals"]
    assert period["months"] == 6
    assert period["expected_rent"] == 34000.0
    assert period["rent_collected"] == 0.0
    assert period["deposits_collected"] == 22000.0
    assert period["total_receipts"] == 22000.0
    assert period["collection_gap"] == 34000.0
    assert period["collection_rate"] == 0.0

    # Flat period fields exposed for simple consumers.
    assert summary["expected_rent_period"] == 34000.0
    assert summary["rent_collected_period"] == 0.0
    assert summary["deposits_collected_period"] == 22000.0
    assert summary["total_receipts_period"] == 22000.0
    assert summary["collection_gap_period"] == 34000.0
    assert summary["collection_rate_period"] == 0.0

    # Current-month compat fields and the legacy all-time deposit figure.
    assert summary["collected_this_month"] == 0.0
    assert summary["total_receipts_this_month"] == 22000.0
    assert summary["deposits_collected_this_month"] == 22000.0
    assert summary["total_collected"] == 0.0
    assert summary["deposits_collected"] == 22000.0


def test_rent_included_in_collected_and_receipts_deposit_excluded_from_rent(db: Session):
    org = _org(db)
    prop, unit, tenant = _property(db, org, "Mixed Payments", 17000)
    lease = _lease(db, org, unit, tenant, 17000, _month_start(0))
    _pay(db, org, lease, tenant, 5000, "rent", date.today())
    _pay(db, org, lease, tenant, 10000, "deposit", date.today())
    _pay(db, org, lease, tenant, 250, "service", date.today())

    last = get_owner_summary(db, org.id)["monthly_rent_history"][-1]
    assert last["expected"] == 17000.0
    assert last["collected"] == 5000.0          # rent only
    assert last["deposits_collected"] == 10000.0  # deposit only
    assert last["total_receipts"] == 15250.0     # rent + deposit + other

    period = get_owner_summary(db, org.id)["period_totals"]
    assert period["rent_collected"] == 5000.0
    assert period["deposits_collected"] == 10000.0
    assert period["total_receipts"] == 15250.0
    assert period["collection_gap"] == 12000.0
    assert period["collection_rate"] == round(5000 / 17000 * 100, 2)


def test_multiple_payments_summed_without_double_count(db: Session):
    org = _org(db)
    prop, unit, tenant = _property(db, org, "Multiple Payments", 17000)
    lease = _lease(db, org, unit, tenant, 17000, _month_start(0))
    _pay(db, org, lease, tenant, 2000, "rent", date.today())
    _pay(db, org, lease, tenant, 3000, "rent", date.today())
    _pay(db, org, lease, tenant, 5000, "deposit", date.today())
    _pay(db, org, lease, tenant, 7000, "deposit", date.today())

    last = get_owner_summary(db, org.id)["monthly_rent_history"][-1]
    assert last["collected"] == 5000.0
    assert last["deposits_collected"] == 12000.0
    assert last["total_receipts"] == 17000.0
    # Only rent + deposit types exist here: receipts must equal their sum,
    # not a doubled or partial total.
    assert last["total_receipts"] == last["collected"] + last["deposits_collected"]


def test_three_and_six_month_periods_aggregate_separately(db: Session):
    org = _org(db)
    prop, unit, tenant = _property(db, org, "Long Lease", 25000)
    lease = _lease(db, org, unit, tenant, 25000, _month_start(7))

    # Older than the 3-month window but inside the 6-month window.
    _pay(db, org, lease, tenant, 8000, "rent", _month_start(4))
    _pay(db, org, lease, tenant, 4000, "deposit", _month_start(4))
    _pay(db, org, lease, tenant, 7000, "rent", _month_start(3))
    _pay(db, org, lease, tenant, 3000, "deposit", _month_start(3))
    # Inside the 3-month window.
    _pay(db, org, lease, tenant, 6000, "rent", _month_start(2))
    _pay(db, org, lease, tenant, 2000, "deposit", _month_start(2))
    _pay(db, org, lease, tenant, 5000, "rent", _month_start(1))
    _pay(db, org, lease, tenant, 1000, "deposit", _month_start(1))
    _pay(db, org, lease, tenant, 4000, "rent", date.today())
    _pay(db, org, lease, tenant, 1000, "deposit", date.today())

    summary6 = get_finance_summary(db, org.id, None, months=6)
    period6 = summary6["period_totals"]
    assert period6["months"] == 6
    assert period6["expected_rent"] == 150000.0
    assert period6["rent_collected"] == 30000.0
    assert period6["deposits_collected"] == 11000.0
    assert period6["total_receipts"] == 41000.0
    assert period6["collection_gap"] == 120000.0
    assert period6["collection_rate"] == round(30000 / 150000 * 100, 2)

    summary3 = get_finance_summary(db, org.id, None, months=3)
    period3 = summary3["period_totals"]
    assert period3["months"] == 3
    assert period3["expected_rent"] == 75000.0
    assert period3["rent_collected"] == 15000.0
    assert period3["deposits_collected"] == 4000.0
    assert period3["total_receipts"] == 19000.0
    assert period3["collection_gap"] == 60000.0
    assert period3["collection_rate"] == round(15000 / 75000 * 100, 2)

    # The current-month compat fields are not reused as the 6-month total.
    assert summary6["total_receipts_this_month"] == 5000.0
    assert summary6["deposits_collected_this_month"] == 1000.0
    assert summary6["total_receipts_period"] == 41000.0


def test_property_and_organization_scoping_preserved(db: Session):
    org = _org(db)
    prop_a, unit_a, tenant_a = _property(db, org, "Property A", 17000)
    prop_b, unit_b, tenant_b = _property(db, org, "Property B", 20000)
    lease_a = _lease(db, org, unit_a, tenant_a, 17000, _month_start(0))
    lease_b = _lease(db, org, unit_b, tenant_b, 20000, _month_start(0))

    _pay(db, org, lease_a, tenant_a, 5000, "rent", date.today())
    _pay(db, org, lease_a, tenant_a, 10000, "deposit", date.today())
    _pay(db, org, lease_b, tenant_b, 20000, "rent", date.today())

    all_summary = get_owner_summary(db, org.id)
    assert all_summary["expected_rent_period"] == 37000.0
    assert all_summary["rent_collected_period"] == 25000.0
    assert all_summary["deposits_collected_period"] == 10000.0
    assert all_summary["total_receipts_period"] == 35000.0

    scope_a = get_owner_summary(db, org.id, prop_a.id)
    assert scope_a["expected_rent_period"] == 17000.0
    assert scope_a["rent_collected_period"] == 5000.0
    assert scope_a["deposits_collected_period"] == 10000.0
    assert scope_a["total_receipts_period"] == 15000.0

    scope_b = get_owner_summary(db, org.id, prop_b.id)
    assert scope_b["expected_rent_period"] == 20000.0
    assert scope_b["rent_collected_period"] == 20000.0
    assert scope_b["deposits_collected_period"] == 0.0
    assert scope_b["total_receipts_period"] == 20000.0

    # Organization scoping: org 2 must not appear in org 1's totals.
    org2 = _org(db)
    prop_c, unit_c, tenant_c = _property(db, org2, "Other Org", 50000)
    lease_c = _lease(db, org2, unit_c, tenant_c, 50000, _month_start(0))
    _pay(db, org2, lease_c, tenant_c, 99999, "rent", date.today())

    org1_summary = get_owner_summary(db, org.id)
    assert org1_summary["expected_rent_period"] == 37000.0
    assert org1_summary["rent_collected_period"] == 25000.0
    assert org1_summary["total_receipts_period"] == 35000.0
    assert org1_summary["deposits_collected_period"] == 10000.0


def test_empty_property_returns_zero_period_totals(db: Session):
    org = _org(db)
    prop, unit, tenant = _property(db, org, "Occupied", 17000)
    _lease(db, org, unit, tenant, 17000, _month_start(0))

    vacant = Property(id=str(uuid.uuid4()), organization_id=org.id, name="Vacant", address="B", city="Nairobi", country="KE")
    db.add(vacant)
    db.flush()

    summary = get_owner_summary(db, org.id, vacant.id)
    assert len(summary["monthly_rent_history"]) == 6
    for entry in summary["monthly_rent_history"]:
        assert entry["expected"] == 0.0
        assert entry["collected"] == 0.0
        assert entry["deposits_collected"] == 0.0
        assert entry["total_receipts"] == 0.0
    assert summary["period_totals"] == {
        "months": 6,
        "expected_rent": 0.0,
        "rent_collected": 0.0,
        "deposits_collected": 0.0,
        "total_receipts": 0.0,
        "collection_gap": 0.0,
        "collection_rate": 0.0,
    }
    assert summary["deposits_collected_period"] == 0.0
    assert summary["total_receipts_period"] == 0.0
    assert summary["collection_rate_period"] == 0.0