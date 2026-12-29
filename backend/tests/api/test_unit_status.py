# backend/tests/api/test_unit_status.py
"""Item 9 (Dec 2026): unit status (available / blocked / under_repair) and
freeze. Blocked, under-repair and frozen units are left out of the monthly
billing run; status and freeze are set through PUT /units/{id}."""
import uuid
from datetime import date

import pytest
from fastapi import BackgroundTasks
from pydantic import ValidationError

from app.api.routes.charges import generate_monthly_charges
from app.api.routes.units import update_unit
from app.models.charge import Charge
from app.models.lease import Lease
from app.models.tenant import Tenant
from app.models.unit import Unit
from app.schemas.rental import UnitUpdate


def _unit(db, property, name, status="available", frozen=False):
    u = Unit(id=str(uuid.uuid4()), property_id=property.id, name=name,
             rent_amount=10000, is_active=True, status=status, is_frozen=frozen)
    db.add(u)
    db.flush()
    return u


def _lease(db, org, unit, phone):
    t = Tenant(id=str(uuid.uuid4()), organization_id=org.id, full_name=f"T {unit.name}", phone=phone)
    db.add(t)
    db.flush()
    lease = Lease(id=str(uuid.uuid4()), organization_id=org.id, unit_id=unit.id, tenant_id=t.id,
                  start_date=date(2026, 1, 1), end_date=None, rent_amount=10000,
                  billing_day=1, status="active")
    db.add(lease)
    db.flush()
    return lease


def test_new_units_default_available_and_unfrozen(db, property):
    u = _unit(db, property, "D1")
    db.refresh(u)
    assert u.status == "available"
    assert u.is_frozen is False


def test_billing_skips_blocked_repair_and_frozen(db, org, landlord_user, landlord_membership, property):
    landlord_membership.role.name = "LANDLORD"
    billed = _lease(db, org, _unit(db, property, "OK1"), "+254711000101")
    blocked = _lease(db, org, _unit(db, property, "BL1", status="blocked"), "+254711000102")
    repair = _lease(db, org, _unit(db, property, "UR1", status="under_repair"), "+254711000103")
    frozen = _lease(db, org, _unit(db, property, "FZ1", frozen=True), "+254711000104")

    res = generate_monthly_charges(
        background_tasks=BackgroundTasks(), billing_date=date(2026, 12, 1),
        current_user=landlord_user, db=db,
    )

    assert res["excluded"] == 3
    billed_leases = {c.lease_id for c in db.query(Charge).filter(Charge.billing_month == date(2026, 12, 1)).all()}
    assert billed.id in billed_leases
    assert not ({blocked.id, repair.id, frozen.id} & billed_leases)


def test_update_sets_status_and_freeze(db, org, landlord_user, landlord_membership, property):
    landlord_membership.role.name = "LANDLORD"
    u = _unit(db, property, "E1")

    out = update_unit(unit_id=u.id, payload=UnitUpdate(status="under_repair", is_frozen=True),
                      current_user=landlord_user, db=db)
    assert out["status"] == "under_repair"
    assert out["is_frozen"] is True

    # Null means "leave as is".
    out = update_unit(unit_id=u.id, payload=UnitUpdate(status=None, name="E1b"),
                      current_user=landlord_user, db=db)
    assert out["status"] == "under_repair"
    assert out["name"] == "E1b"


def test_unknown_status_rejected():
    with pytest.raises(ValidationError):
        UnitUpdate(status="demolished")
