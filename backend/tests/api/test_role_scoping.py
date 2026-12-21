"""Role scoping for leases, tenants and payments (Dec 2026).

Follows the pattern in test_utility_billing.py: route functions are called
directly with a test session.

Setup: one organization, two properties.
  P1 — lease L1 (tenant T1, who has a tenant login)
  P2 — lease L2 (tenant T2)
  Finance user is assigned to P1, property manager to P2.
"""
import uuid
from datetime import date

import pytest
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.orm import Session

from app.api.routes.leases import list_leases, get_lease
from app.api.routes.tenants import list_tenants
from app.api.routes.payments import record_payment
from app.api.routes.units import list_units, create_unit
from app.api.routes.charges import list_charges, generate_monthly_charges
from app.core.roles import LANDLORD, FINANCE, PROPERTY_MANAGER, TENANT
from app.models.lease import Lease
from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.property import Property
from app.models.property_finance_manager import PropertyFinanceManager
from app.models.property_manager import PropertyManager
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.unit import Unit
from app.models.users import User
from app.schemas.finance import PaymentCreate
from app.schemas.rental import UnitCreate
from app.models.charge import Charge


def _id():
    return str(uuid.uuid4())


@pytest.fixture
def world(db: Session):
    org = Organization(id=_id(), name="Scope Org", owner_id=_id())
    db.add(org)
    roles = {name: Role(id=_id(), name=name) for name in (LANDLORD, FINANCE, PROPERTY_MANAGER, TENANT)}
    db.add_all(roles.values())
    db.flush()

    def member(name, role):
        user = User(id=_id(), email=f"{name}@scope.test", full_name=name, password_hash="x")
        db.add(user)
        db.add(OrganizationMember(id=_id(), user_id=user.id, organization_id=org.id, role_id=roles[role].id))
        return user

    landlord = member("landlord", LANDLORD)
    finance = member("finance", FINANCE)
    manager = member("manager", PROPERTY_MANAGER)
    tenant_user = member("tenantuser", TENANT)

    p1 = Property(id=_id(), name="P1", address="a", city="Nairobi", country="Kenya", organization_id=org.id)
    p2 = Property(id=_id(), name="P2", address="b", city="Nairobi", country="Kenya", organization_id=org.id)
    db.add_all([p1, p2])
    db.flush()
    u1 = Unit(id=_id(), property_id=p1.id, name="A1", rent_amount=10000, is_active=True)
    u2 = Unit(id=_id(), property_id=p2.id, name="B1", rent_amount=12000, is_active=True)
    db.add_all([u1, u2])

    t1 = Tenant(id=_id(), organization_id=org.id, full_name="Tenant One", phone="+254711000001", user_id=tenant_user.id)
    t2 = Tenant(id=_id(), organization_id=org.id, full_name="Tenant Two", phone="+254711000002", user_id=None)
    db.add_all([t1, t2])
    db.flush()

    l1 = Lease(id=_id(), organization_id=org.id, unit_id=u1.id, tenant_id=t1.id,
               start_date=date(2026, 1, 1), rent_amount=10000, status="active")
    l2 = Lease(id=_id(), organization_id=org.id, unit_id=u2.id, tenant_id=t2.id,
               start_date=date(2026, 1, 1), rent_amount=12000, status="active")
    db.add_all([l1, l2])

    db.add(PropertyFinanceManager(id=_id(), property_id=p1.id, user_id=finance.id))
    db.add(PropertyManager(id=_id(), property_id=p2.id, user_id=manager.id))
    db.flush()

    for lease in (l1, l2):
        db.add(Charge(id=_id(), organization_id=org.id, lease_id=lease.id, amount=lease.rent_amount,
                      amount_paid=0, charge_type="rent", due_date=date(2026, 1, 1),
                      billing_month=date(2026, 1, 1), status="pending"))
    db.flush()

    return dict(landlord=landlord, finance=finance, manager=manager, tenant_user=tenant_user,
                l1=l1, l2=l2, t1=t1, t2=t2, p1=p1, u1=u1, u2=u2)


def _lease_ids(db, user):
    return {l["id"] for l in list_leases(status=None, property_id=None, unit_id=None, current_user=user, db=db)}


def test_landlord_sees_every_lease(db: Session, world):
    assert _lease_ids(db, world["landlord"]) == {world["l1"].id, world["l2"].id}


def test_finance_sees_only_assigned_property(db: Session, world):
    assert _lease_ids(db, world["finance"]) == {world["l1"].id}


def test_manager_sees_only_assigned_property(db: Session, world):
    assert _lease_ids(db, world["manager"]) == {world["l2"].id}


def test_tenant_sees_only_own_lease(db: Session, world):
    assert _lease_ids(db, world["tenant_user"]) == {world["l1"].id}


def test_lease_outside_scope_reads_as_not_found(db: Session, world):
    with pytest.raises(HTTPException) as exc:
        get_lease(lease_id=world["l2"].id, current_user=world["finance"], db=db)
    assert exc.value.status_code == 404


def test_finance_tenant_list_is_scoped(db: Session, world):
    names = {t["full_name"] for t in list_tenants(search=None, current_user=world["finance"], db=db)}
    assert names == {"Tenant One"}


def _payment(lease, tenant):
    return PaymentCreate(
        tenant_id=tenant.id, lease_id=lease.id, amount=5000,
        payment_method="mpesa", reference="REF1", payment_date=date.today(),
        payment_type="rent",
    )


def test_finance_records_payment_in_scope(db: Session, world):
    res = record_payment(payload=_payment(world["l1"], world["t1"]), background_tasks=BackgroundTasks(),
                         current_user=world["finance"], db=db)
    assert res["lease_id"] == world["l1"].id


def test_finance_cannot_record_payment_outside_scope(db: Session, world):
    with pytest.raises(HTTPException) as exc:
        record_payment(payload=_payment(world["l2"], world["t2"]), background_tasks=BackgroundTasks(),
                       current_user=world["finance"], db=db)
    assert exc.value.status_code == 404


def test_manager_cannot_record_payment(db: Session, world):
    with pytest.raises(HTTPException) as exc:
        record_payment(payload=_payment(world["l2"], world["t2"]), background_tasks=BackgroundTasks(),
                       current_user=world["manager"], db=db)
    assert exc.value.status_code == 403


def test_payment_tenant_must_match_lease(db: Session, world):
    with pytest.raises(HTTPException) as exc:
        record_payment(payload=_payment(world["l1"], world["t2"]), background_tasks=BackgroundTasks(),
                       current_user=world["landlord"], db=db)
    assert exc.value.status_code in (400, 404)


# ─── Units, charges, billing run ───

def _unit_ids(db, user):
    return {u["id"] for u in list_units(property_id=None, current_user=user, db=db)}


def test_units_are_scoped(db: Session, world):
    assert _unit_ids(db, world["landlord"]) == {world["u1"].id, world["u2"].id}
    assert _unit_ids(db, world["finance"]) == {world["u1"].id}
    assert _unit_ids(db, world["manager"]) == {world["u2"].id}
    assert _unit_ids(db, world["tenant_user"]) == set()


def test_only_landlord_creates_units(db: Session, world):
    payload = UnitCreate(property_id=world["p1"].id, name="A2", rent_amount=9000)
    with pytest.raises(HTTPException) as exc:
        create_unit(payload=payload, current_user=world["manager"], db=db)
    assert exc.value.status_code == 403


def _charge_lease_ids(db, user):
    rows = list_charges(status=None, lease_id=None, property_id=None, search=None,
                        limit=None, offset=0, current_user=user, db=db)
    return {c["lease_id"] for c in rows}


def test_charges_are_scoped(db: Session, world):
    assert _charge_lease_ids(db, world["landlord"]) == {world["l1"].id, world["l2"].id}
    assert _charge_lease_ids(db, world["finance"]) == {world["l1"].id}
    assert _charge_lease_ids(db, world["manager"]) == {world["l2"].id}
    assert _charge_lease_ids(db, world["tenant_user"]) == {world["l1"].id}


def test_manager_cannot_run_billing(db: Session, world):
    with pytest.raises(HTTPException) as exc:
        generate_monthly_charges(background_tasks=BackgroundTasks(), billing_date=date(2026, 3, 1),
                                 current_user=world["manager"], db=db)
    assert exc.value.status_code == 403


def test_finance_billing_run_only_bills_assigned_leases(db: Session, world):
    generate_monthly_charges(background_tasks=BackgroundTasks(), billing_date=date(2026, 3, 1),
                             current_user=world["finance"], db=db)
    march = db.query(Charge).filter(Charge.billing_month == date(2026, 3, 1)).all()
    assert {c.lease_id for c in march} == {world["l1"].id}
