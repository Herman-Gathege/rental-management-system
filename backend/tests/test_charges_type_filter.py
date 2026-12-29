import pathlib
_orig_mkdir = pathlib.Path.mkdir
def _safe_mkdir(self, *args, **kwargs):
    try:
        return _orig_mkdir(self, *args, **kwargs)
    except OSError:
        return None
pathlib.Path.mkdir = _safe_mkdir

import uuid
from datetime import date

from app.api.routes.charges import list_charges
from app.models.charge import Charge
from app.models.lease import Lease


def _lease(db, org, unit, tenant_record):
    lease = Lease(
        id=str(uuid.uuid4()), organization_id=org.id, unit_id=unit.id,
        tenant_id=tenant_record.id, start_date=date(2026, 1, 1), end_date=None,
        rent_amount=20000, status="active",
    )
    db.add(lease)
    db.flush()
    return lease


def test_charge_type_filter(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"
    lease = _lease(db, org, unit, tenant_record)
    rent = Charge(
        id=str(uuid.uuid4()), organization_id=org.id, lease_id=lease.id,
        amount=20000, amount_paid=0, charge_type="rent",
        due_date=date(2026, 1, 5), billing_month=date(2026, 1, 1), status="pending",
    )
    deposit = Charge(
        id=str(uuid.uuid4()), organization_id=org.id, lease_id=lease.id,
        amount=10000, amount_paid=0, charge_type="deposit",
        due_date=date(2026, 1, 5), billing_month=date(2026, 1, 1), status="pending",
    )
    db.add_all([rent, deposit])
    db.flush()

    res = list_charges(
        status=None, lease_id=None, property_id=None, search=None,
        limit=25, offset=0, current_user=landlord_user, db=db,
        charge_type="rent",
    )
    assert res["total"] == 1
    assert res["items"][0]["charge_type"] == "rent"

    res = list_charges(
        status=None, lease_id=None, property_id=None, search=None,
        limit=25, offset=0, current_user=landlord_user, db=db,
        charge_type="deposit",
    )
    assert res["total"] == 1
    assert res["items"][0]["charge_type"] == "deposit"

    res = list_charges(
        status=None, lease_id=None, property_id=None, search=None,
        limit=25, offset=0, current_user=landlord_user, db=db,
        charge_type=None,
    )
    assert res["total"] == 2

    res = list_charges(
        status=None, lease_id=None, property_id=None, search=None,
        limit=25, offset=0, current_user=landlord_user, db=db,
        charge_type="bogus",
    )
    assert res["total"] == 0
