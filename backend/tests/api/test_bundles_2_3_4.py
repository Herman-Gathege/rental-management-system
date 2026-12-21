"""Tests for Bundles 2-4 (Dec 2026).

  Bundle 2 — transfer a tenant between units (tenancy chain)
  Bundle 3 — optional per-type deposits on lease create / edit
  Bundle 4 — optional deposit columns in the tenant bulk upload

Route and service functions are called directly with the test session,
following test_utility_billing.py / test_role_scoping.py. Roles are created
with the app's uppercase constants (conftest's own role fixtures are
lowercase and would fail the role checks).
"""
import uuid
from datetime import date, timedelta

import pytest
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.orm import Session

from app.api.routes.leases import create_lease, update_lease, transfer_lease_route, LeaseTransferRequest
from app.api.routes.payments import record_payment
from app.core.roles import LANDLORD, FINANCE
from app.models.charge import Charge
from app.models.lease import Lease
from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.property import Property
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.unit import Unit
from app.models.users import User
from app.schemas.finance import PaymentCreate
from app.schemas.rental import LeaseCreate, LeaseUpdate
from app.services import bulk_upload_service as bulk
from app.services.billing_service import tenancy_rent_balance, deposit_remaining


def _id():
    return str(uuid.uuid4())


@pytest.fixture
def setup(db: Session):
    org = Organization(id=_id(), name="Bundles Org", owner_id=_id())
    db.add(org)
    roles = {n: Role(id=_id(), name=n) for n in (LANDLORD, FINANCE)}
    db.add_all(roles.values())
    db.flush()

    def member(email, role):
        u = User(id=_id(), email=email, full_name=email.split("@")[0], password_hash="x")
        db.add(u)
        db.add(OrganizationMember(id=_id(), user_id=u.id, organization_id=org.id, role_id=roles[role].id))
        return u

    landlord = member("landlord@bundles.test", LANDLORD)
    finance = member("finance@bundles.test", FINANCE)

    prop = Property(id=_id(), organization_id=org.id, name="Riverside", address="1 Rd", city="Nairobi",
                    country="Kenya", offers_water_deposit=True, offers_garbage_deposit=True)
    plain = Property(id=_id(), organization_id=org.id, name="Plain Court", address="2 Rd", city="Nairobi",
                     country="Kenya")
    db.add_all([prop, plain])
    db.flush()
    units = {n: Unit(id=_id(), property_id=prop.id, name=n, rent_amount=20000, is_active=True)
             for n in ("A1", "A2", "A3")}
    units["P1"] = Unit(id=_id(), property_id=plain.id, name="P1", rent_amount=15000, is_active=True)
    db.add_all(units.values())
    tenant = Tenant(id=_id(), organization_id=org.id, full_name="Mary Tenant", phone="+254711222333")
    tenant2 = Tenant(id=_id(), organization_id=org.id, full_name="Other Tenant", phone="+254711222444")
    db.add_all([tenant, tenant2])
    db.flush()
    return dict(org=org, landlord=landlord, finance=finance, prop=prop, plain=plain,
                units=units, tenant=tenant, tenant2=tenant2)


def _create(db, s, unit="A1", tenant=None, **extra):
    payload = LeaseCreate(
        unit_id=s["units"][unit].id,
        tenant_id=(tenant or s["tenant"]).id,
        start_date=date(2026, 1, 1),
        rent_amount=20000,
        **extra,
    )
    return create_lease(payload=payload, background_tasks=BackgroundTasks(),
                        current_user=s["landlord"], db=db)


def _deposits(db, lease_ids):
    return {
        (c.deposit_kind or "base"): float(c.amount)
        for c in db.query(Charge).filter(Charge.lease_id.in_(lease_ids), Charge.charge_type == "deposit").all()
    }


def _pay(db, s, lease_id, amount, kind="rent"):
    record_payment(
        payload=PaymentCreate(tenant_id=s["tenant"].id, lease_id=lease_id, amount=amount,
                              payment_method="mpesa", reference=_id()[:8],
                              payment_date=date(2026, 1, 15), payment_type=kind),
        background_tasks=BackgroundTasks(), current_user=s["landlord"], db=db,
    )


# ─── Bundle 3: optional deposits ───────────────────────────────────────────

def test_base_deposit_only(db: Session, setup):
    lease = _create(db, setup, deposit_amount=10000)
    assert _deposits(db, [lease["id"]]) == {"base": 10000.0}


def test_base_deposit_zero_creates_no_charge(db: Session, setup):
    lease = _create(db, setup, deposit_amount=0)
    assert _deposits(db, [lease["id"]]) == {}


def test_base_deposit_missing_is_refused(db: Session, setup):
    with pytest.raises(HTTPException) as exc:
        _create(db, setup)
    assert exc.value.status_code == 400


def test_optional_deposits_each_get_a_charge(db: Session, setup):
    lease = _create(db, setup, deposit_amount=10000,
                    water_deposit_rate=150, water_deposit_basis=20, garbage_deposit=500)
    assert _deposits(db, [lease["id"]]) == {"base": 10000.0, "water": 3000.0, "garbage": 500.0}


def test_switched_off_deposit_is_refused(db: Session, setup):
    with pytest.raises(HTTPException) as exc:
        _create(db, setup, unit="P1", deposit_amount=0, garbage_deposit=500)
    assert exc.value.status_code == 400


def test_negative_optional_deposit_is_refused(db: Session, setup):
    with pytest.raises(HTTPException) as exc:
        _create(db, setup, deposit_amount=0, garbage_deposit=-1)
    assert exc.value.status_code == 400


def test_edit_raise_and_clear_unpaid_deposit(db: Session, setup):
    lease = _create(db, setup, deposit_amount=0, garbage_deposit=500)
    update_lease(lease_id=lease["id"], payload=LeaseUpdate(garbage_deposit=800),
                 current_user=setup["landlord"], db=db)
    assert _deposits(db, [lease["id"]]) == {"garbage": 800.0}
    update_lease(lease_id=lease["id"], payload=LeaseUpdate(garbage_deposit=None),
                 current_user=setup["landlord"], db=db)
    assert _deposits(db, [lease["id"]]) == {}


# A refused edit rolls the session back (as the route should), which in the
# test database also removes this test's setup — so each of these tests ends
# with exactly one refused edit.

def test_edit_cannot_lower_below_paid(db: Session, setup):
    lease = _create(db, setup, deposit_amount=0, garbage_deposit=500)
    _pay(db, setup, lease["id"], 300, kind="deposit")
    with pytest.raises(HTTPException) as exc:
        update_lease(lease_id=lease["id"], payload=LeaseUpdate(garbage_deposit=200),
                     current_user=setup["landlord"], db=db)
    assert exc.value.status_code == 400


def test_edit_cannot_clear_partly_paid_deposit(db: Session, setup):
    lease = _create(db, setup, deposit_amount=0, garbage_deposit=500)
    _pay(db, setup, lease["id"], 300, kind="deposit")
    with pytest.raises(HTTPException) as exc:
        update_lease(lease_id=lease["id"], payload=LeaseUpdate(garbage_deposit=None),
                     current_user=setup["landlord"], db=db)
    assert exc.value.status_code == 400


# ─── Bundle 2: transfer ────────────────────────────────────────────────────

def _lease_with_arrears(db, s):
    lease = _create(db, s, deposit_amount=10000)
    db.add(Charge(id=_id(), organization_id=s["org"].id, lease_id=lease["id"], amount=20000,
                  amount_paid=0, charge_type="rent", due_date=date(2026, 1, 1),
                  billing_month=date(2026, 1, 1), status="pending"))
    db.flush()
    _pay(db, s, lease["id"], 15000)          # 5,000 rent arrears
    _pay(db, s, lease["id"], 4000, "deposit")  # 6,000 deposit still due
    return lease


def _transfer(db, s, lease_id, unit="A2", when=None, user=None):
    return transfer_lease_route(
        lease_id=lease_id,
        payload=LeaseTransferRequest(target_unit_id=s["units"][unit].id, rent_amount=22000,
                                     effective_date=when or date(2026, 1, 20)),
        current_user=user or s["landlord"], db=db,
    )


def test_transfer_keeps_one_balance_and_one_deposit(db: Session, setup):
    lease = _lease_with_arrears(db, setup)
    before_rent = tenancy_rent_balance(db, lease["id"])
    before_dep = deposit_remaining(db, lease["id"])
    deposit_count = db.query(Charge).filter(Charge.charge_type == "deposit").count()

    res = _transfer(db, setup, lease["id"])
    new_id = res["lease"]["id"]

    old = db.query(Lease).filter(Lease.id == lease["id"]).one()
    new = db.query(Lease).filter(Lease.id == new_id).one()
    assert old.status == "transferred"
    assert new.status == "active" and new.unit_id == setup["units"]["A2"].id
    assert new.transferred_from_lease_id == old.id and new.tenant_id == old.tenant_id
    assert tenancy_rent_balance(db, new_id) == pytest.approx(before_rent)
    assert deposit_remaining(db, new_id) == pytest.approx(before_dep)
    assert db.query(Charge).filter(Charge.charge_type == "deposit").count() == deposit_count


def test_payment_on_new_unit_clears_old_arrears(db: Session, setup):
    lease = _lease_with_arrears(db, setup)
    new_id = _transfer(db, setup, lease["id"])["lease"]["id"]
    _pay(db, setup, new_id, 5000)
    old_charge = db.query(Charge).filter(Charge.lease_id == lease["id"], Charge.charge_type == "rent").one()
    assert old_charge.status == "paid"


def test_transfer_to_occupied_unit_is_refused(db: Session, setup):
    lease = _create(db, setup, deposit_amount=0)
    _create(db, setup, unit="A2", tenant=setup["tenant2"], deposit_amount=0)
    with pytest.raises(HTTPException) as exc:
        _transfer(db, setup, lease["id"], unit="A2")
    assert exc.value.status_code in (400, 409)


def test_transfer_in_future_is_refused(db: Session, setup):
    lease = _create(db, setup, deposit_amount=0)
    with pytest.raises(HTTPException) as exc:
        _transfer(db, setup, lease["id"], when=date.today() + timedelta(days=5))
    assert exc.value.status_code == 400


def test_finance_cannot_transfer(db: Session, setup):
    lease = _create(db, setup, deposit_amount=0)
    with pytest.raises(HTTPException) as exc:
        _transfer(db, setup, lease["id"], user=setup["finance"])
    assert exc.value.status_code == 403


# ─── Bundle 4: bulk upload optional deposit columns ────────────────────────

OLD_HEADER = ("full_name,phone,email,alternative_phone,id_number,emergency_contact,"
              "property_name,unit,rent_amount,deposit_amount,start_date,end_date,billing_day,lease_status")
NEW_HEADER = OLD_HEADER + ",water_deposit_rate,water_deposit_basis,garbage_deposit,electricity_deposit,service_charge_deposit"


def _csv(header, *rows):
    return (header + "\n" + "\n".join(rows) + "\n").encode()


def test_bulk_old_format_still_works(db: Session, setup):
    data = _csv(OLD_HEADER, "Ann,0711000101,,,,,Riverside,A1,20000,5000,2026-12-01,,1,active")
    result = bulk.parse_and_import_tenants(db, setup["org"].id, data).to_dict()
    assert result["imported_count"] == 1
    lease = db.query(Lease).filter(Lease.unit_id == setup["units"]["A1"].id).one()
    assert _deposits(db, [lease.id]) == {"base": 5000.0}


def test_bulk_new_columns_create_charges(db: Session, setup):
    data = _csv(NEW_HEADER, "Ben,0711000102,,,,,Riverside,A1,20000,5000,2026-12-01,,1,active,150,20,500,,")
    result = bulk.parse_and_import_tenants(db, setup["org"].id, data).to_dict()
    assert result["imported_count"] == 1
    lease = db.query(Lease).filter(Lease.unit_id == setup["units"]["A1"].id).one()
    assert _deposits(db, [lease.id]) == {"base": 5000.0, "water": 3000.0, "garbage": 500.0}


def test_bulk_invalid_value_rejects_only_that_row(db: Session, setup):
    data = _csv(
        NEW_HEADER,
        "Cy,0711000103,,,,,Riverside,A1,20000,5000,2026-12-01,,1,active,,,abc,,",
        "Di,0711000104,,,,,Riverside,A2,20000,5000,2026-12-01,,1,active,,,500,,",
    )
    result = bulk.parse_and_import_tenants(db, setup["org"].id, data).to_dict()
    assert result["imported_count"] == 1 and result["skipped_count"] == 1
    assert "garbage_deposit" in result["skipped"][0]["reason"]


def test_bulk_preview_writes_nothing(db: Session, setup):
    data = _csv(NEW_HEADER, "Ed,0711000105,,,,,Riverside,A1,20000,5000,2026-12-01,,1,active,150,20,,,")
    before = db.query(Lease).count()
    preview = bulk.build_tenant_preview(db, setup["org"].id, data)
    assert preview["ready_count"] == 1
    assert preview["rows"][0]["optional_deposits"]["water"] == "3000.00"
    assert db.query(Lease).count() == before