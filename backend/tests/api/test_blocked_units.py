# backend/tests/api/test_blocked_units.py
"""Dec 2026: a unit that's Blocked or Under repair can't take a tenant —
Create Lease and the bulk tenant upload refuse it with the reason, and the
reason note is cleared when the unit goes back to Available.
Each test ends with at most one refused call (a refusal can roll back the
session and wipe the test's own setup)."""
import uuid
from datetime import date

import pytest
from fastapi import BackgroundTasks, HTTPException

from app.api.routes.leases import create_lease
from app.api.routes.units import update_unit
from app.models.unit import Unit
from app.schemas.rental import LeaseCreate, UnitUpdate
from app.services.bulk_upload_service import _validate_lease_row
from app.services.unit_availability import unit_block_reason


def _unit(db, property, name, status="available", note=None):
    u = Unit(id=str(uuid.uuid4()), property_id=property.id, name=name, rent_amount=10000,
             is_active=True, status=status, status_note=note)
    db.add(u)
    db.flush()
    return u


def test_block_reason_message(db, property):
    assert unit_block_reason(_unit(db, property, "OK1")) is None
    msg = unit_block_reason(_unit(db, property, "BL1", "blocked", "Construction until March"))
    assert "BL1 is blocked" in msg and "Construction until March" in msg
    assert "under repair" in unit_block_reason(_unit(db, property, "UR1", "under_repair"))


def test_create_lease_on_blocked_unit_refused(db, org, landlord_user, landlord_membership, property, tenant_record):
    landlord_membership.role.name = "LANDLORD"
    u = _unit(db, property, "BL2", "blocked", "Renovation")
    payload = LeaseCreate(unit_id=u.id, tenant_id=tenant_record.id, start_date=date(2026, 12, 1),
                          rent_amount=10000, deposit_amount=0)
    with pytest.raises(HTTPException) as exc:
        create_lease(payload=payload, background_tasks=BackgroundTasks(),
                     current_user=landlord_user, db=db)
    assert exc.value.status_code == 400
    assert "Renovation" in exc.value.detail


def test_bulk_row_on_blocked_unit_rejected_but_past_lease_allowed(db, property):
    u = _unit(db, property, "BL3", "under_repair", "Roof")
    props = {property.name.lower(): property.id}
    units = {(property.id, "bl3"): u.id}
    blocked = {u.id: unit_block_reason(u)}
    base = {"property_name": property.name, "unit": "BL3", "rent_amount": "10000",
            "start_date": "2025-01-01"}

    _, _, err = _validate_lease_row(dict(base), 2, props, units, set(), set(), {}, blocked)
    assert "under repair" in err and "Roof" in err

    past = dict(base, end_date="2025-06-30", lease_status="ended")
    data, _, err = _validate_lease_row(past, 3, props, units, set(), set(), {}, blocked)
    assert err == "" and data["unit_id"] == u.id


def test_note_saved_and_cleared_when_available(db, org, landlord_user, landlord_membership, property):
    landlord_membership.role.name = "LANDLORD"
    u = _unit(db, property, "E9")

    out = update_unit(unit_id=u.id, payload=UnitUpdate(status="blocked", status_note="  Owner use  "),
                      current_user=landlord_user, db=db)
    assert out["status_note"] == "Owner use"

    out = update_unit(unit_id=u.id, payload=UnitUpdate(status="available"),
                      current_user=landlord_user, db=db)
    assert out["status"] == "available"
    assert out["status_note"] is None
