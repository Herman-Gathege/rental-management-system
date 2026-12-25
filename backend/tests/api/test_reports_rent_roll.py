"""Regression tests for the Rent Roll full-outstanding breakdown."""
import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.services.expense_report_service import rent_roll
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

    def tenant(name):
        t = Tenant(id=str(uuid.uuid4()), organization_id=org.id, full_name=name, phone="+254725123456")
        db.add(t)
        db.flush()
        return t

    def lease_for(t, deposit):
        u = Unit(id=str(uuid.uuid4()), property_id=prop.id, name="A1", rent_amount=25000, is_active=True)
        db.add(u)
        db.flush()
        l = Lease(id=str(uuid.uuid4()), organization_id=org.id, unit_id=u.id, tenant_id=t.id,
                  start_date=date(2026, 1, 1), end_date=None, rent_amount=25000,
                  deposit_amount=deposit, status="active")
        db.add(l)
        db.flush()
        return l, t.id

    def charge(lid, amount, paid, ctype, status="pending"):
        c = Charge(id=str(uuid.uuid4()), organization_id=org.id, lease_id=lid, amount=amount,
                   amount_paid=paid, charge_type=ctype, due_date=date(2026, 12, 1),
                   billing_month=date(2026, 12, 1), status=status)
        db.add(c)

    def deposit_payment(lid, tenant_id, amount):
        p = Payment(id=str(uuid.uuid4()), organization_id=org.id, tenant_id=tenant_id, lease_id=lid,
                    amount=amount, payment_method="mpesa", reference="DEP",
                    payment_date=date(2026, 12, 1), payment_type="deposit")
        db.add(p)

    herman, herman_tid = lease_for(tenant("Herman Remington"), 12000)
    anne, anne_tid = lease_for(tenant("Anne Tumakai"), 12000)
    hunter, hunter_tid = lease_for(tenant("Hunter Hunterr"), 10000)

    # Herman: unpaid deposit charge + overdue rent
    charge(herman.id, 12000, 0, "deposit", "pending")
    charge(herman.id, 12000, 0, "rent", "overdue")
    # Anne: paid deposit charge + fees
    charge(anne.id, 12000, 12000, "deposit", "paid")
    charge(anne.id, 100, 0, "service", "overdue")
    charge(anne.id, 100, 0, "electricity", "overdue")
    charge(anne.id, 100, 0, "garbage", "overdue")
    charge(anne.id, 12000, 0, "rent", "overdue")
    # Hunter: paid deposit charge + garbage + rent
    charge(hunter.id, 10000, 10000, "deposit", "paid")
    charge(hunter.id, 120, 0, "garbage", "overdue")
    charge(hunter.id, 10000, 0, "rent", "overdue")

    # Actual deposit receipts for paid deposits
    deposit_payment(anne.id, anne_tid, 12000)
    deposit_payment(hunter.id, hunter_tid, 10000)

    db.flush()
    return org.id, [herman.id, anne.id, hunter.id]


def test_rent_roll_separates_rent_other_and_total(db: Session):
    org_id, _ = _setup(db)
    rows = rent_roll(db, org_id=org_id, property_ids=None, active_only=True)
    by_name = {r["tenant_name"]: r for r in rows}

    assert round(by_name["Herman Remington"]["balance"]) == 12000
    assert round(by_name["Herman Remington"]["other_outstanding"]) == 12000
    assert round(by_name["Herman Remington"]["total_outstanding"]) == 24000
    assert round(by_name["Herman Remington"]["deposit_held"]) == 0
    assert round(by_name["Herman Remington"]["deposit_owed"]) == 12000

    assert round(by_name["Anne Tumakai"]["balance"]) == 12000
    assert round(by_name["Anne Tumakai"]["other_outstanding"]) == 300
    assert round(by_name["Anne Tumakai"]["total_outstanding"]) == 12300
    assert round(by_name["Anne Tumakai"]["deposit_held"]) == 12000
    assert round(by_name["Anne Tumakai"]["deposit_owed"]) == 0

    assert round(by_name["Hunter Hunterr"]["balance"]) == 10000
    assert round(by_name["Hunter Hunterr"]["other_outstanding"]) == 120
    assert round(by_name["Hunter Hunterr"]["total_outstanding"]) == 10120
    assert round(by_name["Hunter Hunterr"]["deposit_held"]) == 10000

    assert round(sum(r["total_outstanding"] for r in rows)) == 46420
