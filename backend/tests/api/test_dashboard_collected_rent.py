"""Rent collection must exclude deposit/service/utility receipts."""
import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.services.dashboard_service import get_owner_summary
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
    return org.id, prop.id, lease.id, tenant.id


def _pay(db, org_id, lease_id, tenant_id, amount, ptype, days_ago=0):
    p = Payment(
        id=str(uuid.uuid4()), organization_id=org_id, tenant_id=tenant_id, lease_id=lease_id,
        amount=amount, payment_method="mpesa", reference="REF", payment_date=date.today() - timedelta(days=days_ago),
        payment_type=ptype,
    )
    db.add(p)


def test_monthly_history_collects_rent_only(db: Session):
    org_id, prop_id, lease_id, tenant_id = _setup(db)
    _pay(db, org_id, lease_id, tenant_id, 12000, "deposit")
    _pay(db, org_id, lease_id, tenant_id, 5000, "rent")
    _pay(db, org_id, lease_id, tenant_id, 300, "service")
    db.flush()

    summary = get_owner_summary(db, org_id)
    last = summary["monthly_rent_history"][-1]
    assert last["collected"] == 5000.0  # rent only
    assert summary["collected_this_month"] == 5000.0
    assert summary["total_receipts_this_month"] == 17300.0  # all types


def test_rent_and_deposit_split_rent_only_rent_only(db: Session):
    org_id, prop_id, lease_id, tenant_id = _setup(db)
    _pay(db, org_id, lease_id, tenant_id, 10000, "deposit")
    _pay(db, org_id, lease_id, tenant_id, 4000, "rent")
    db.flush()

    summary = get_owner_summary(db, org_id)
    assert summary["monthly_rent_history"][-1]["collected"] == 4000.0
    assert summary["total_receipts_this_month"] == 14000.0


def test_multiple_rent_payments_sum_without_double_count(db: Session):
    org_id, prop_id, lease_id, tenant_id = _setup(db)
    _pay(db, org_id, lease_id, tenant_id, 2000, "rent")
    _pay(db, org_id, lease_id, tenant_id, 3000, "rent")
    _pay(db, org_id, lease_id, tenant_id, 5000, "rent")
    db.flush()

    summary = get_owner_summary(db, org_id)
    assert summary["monthly_rent_history"][-1]["collected"] == 10000.0


def test_property_scope_limits_collections(db: Session):
    org_id, prop_id, lease_id, tenant_id = _setup(db)
    _pay(db, org_id, lease_id, tenant_id, 5000, "rent")
    _pay(db, org_id, lease_id, tenant_id, 7000, "deposit")
    db.flush()

    scoped = get_owner_summary(db, org_id, prop_id)
    assert scoped["monthly_rent_history"][-1]["collected"] == 5000.0
    assert scoped["total_receipts_this_month"] == 12000.0
