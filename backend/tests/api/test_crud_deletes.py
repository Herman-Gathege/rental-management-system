# backend/tests/api/test_crud_deletes.py
"""Item 7 (Dec 2026): deleting properties, units and tenants.

Empty records delete; anything carrying lease history (or a property that
still has units) is refused with a clear 400, never cascaded away.
Each test ends with at most one refused call: a refused delete rolls back
the session, which would wipe the test's own setup."""
import uuid
from datetime import date

import pytest
from fastapi import HTTPException

from app.api.routes.properties import delete_property
from app.api.routes.units import delete_unit
from app.api.routes.tenants import delete_tenant
from app.models.lease import Lease
from app.models.property import Property
from app.models.tenant import Tenant
from app.models.unit import Unit


def _ended_lease(db, org, unit, tenant_record):
    db.add(Lease(
        id=str(uuid.uuid4()), organization_id=org.id, unit_id=unit.id,
        tenant_id=tenant_record.id, start_date=date(2025, 1, 1),
        end_date=date(2025, 12, 31), rent_amount=20000, status="ended",
    ))
    db.flush()


def test_delete_empty_property(db, org, landlord_user, landlord_membership):
    landlord_membership.role.name = "LANDLORD"
    prop = Property(id=str(uuid.uuid4()), organization_id=org.id, name="Empty Court",
                    address="A", city="Nairobi", country="KE")
    db.add(prop)
    db.flush()

    res = delete_property(property_id=prop.id, current_user=landlord_user, db=db)
    assert "deleted" in res["message"]
    assert db.query(Property).filter(Property.id == prop.id).first() is None


def test_delete_property_with_units_refused(db, org, landlord_user, landlord_membership, property, unit):
    landlord_membership.role.name = "LANDLORD"
    with pytest.raises(HTTPException) as exc:
        delete_property(property_id=property.id, current_user=landlord_user, db=db)
    assert exc.value.status_code == 400
    assert "units first" in exc.value.detail


def test_delete_empty_unit(db, org, landlord_user, landlord_membership, property):
    landlord_membership.role.name = "LANDLORD"
    u = Unit(id=str(uuid.uuid4()), property_id=property.id, name="Z9", rent_amount=10000, is_active=True)
    db.add(u)
    db.flush()

    delete_unit(unit_id=u.id, current_user=landlord_user, db=db)
    assert db.query(Unit).filter(Unit.id == u.id).first() is None


def test_delete_unit_with_lease_history_refused(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"
    _ended_lease(db, org, unit, tenant_record)
    with pytest.raises(HTTPException) as exc:
        delete_unit(unit_id=unit.id, current_user=landlord_user, db=db)
    assert exc.value.status_code == 400
    assert "lease history" in exc.value.detail


def test_delete_tenant_with_lease_history_refused(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"
    _ended_lease(db, org, unit, tenant_record)
    with pytest.raises(HTTPException) as exc:
        delete_tenant(tenant_id=tenant_record.id, current_user=landlord_user, db=db)
    assert exc.value.status_code == 400
    assert "lease history" in exc.value.detail


def test_delete_tenant_without_leases(db, org, landlord_user, landlord_membership):
    landlord_membership.role.name = "LANDLORD"
    t = Tenant(id=str(uuid.uuid4()), organization_id=org.id, full_name="No Lease", phone="+254711000999")
    db.add(t)
    db.flush()

    delete_tenant(tenant_id=t.id, current_user=landlord_user, db=db)
    assert db.query(Tenant).filter(Tenant.id == t.id).first() is None
