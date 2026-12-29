# backend/tests/api/test_rent_roll_ended.py
"""Item C (Dec 2026): the rent roll returns ended leases, and the Reports
Lease Status filter is applied on the server."""
import uuid
from datetime import date

from app.api.routes.expense_reports import rent_roll
from app.models.lease import Lease


def _lease(db, org, unit, tenant_record, status, start, end):
    lease = Lease(
        id=str(uuid.uuid4()),
        organization_id=org.id,
        unit_id=unit.id,
        tenant_id=tenant_record.id,
        start_date=start,
        end_date=end,
        rent_amount=20000,
        status=status,
    )
    db.add(lease)
    db.flush()
    return lease


def test_rent_roll_includes_ended_leases(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"  # app compares uppercase role constants
    _lease(db, org, unit, tenant_record, "ended", date(2025, 1, 1), date(2025, 12, 31))
    _lease(db, org, unit, tenant_record, "active", date(2026, 1, 1), None)

    rows = rent_roll(
        property_id=None, active_only=True, search=None,
        limit=None, offset=0, current_user=landlord_user, db=db,
    )
    statuses = sorted(r["status"] for r in rows)
    assert statuses == ["Active", "Ended"]


def test_rent_roll_search_finds_ended(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    landlord_membership.role.name = "LANDLORD"
    _lease(db, org, unit, tenant_record, "ended", date(2025, 1, 1), date(2025, 12, 31))

    res = rent_roll(
        property_id=None, active_only=True, search="ended",
        limit=25, offset=0, current_user=landlord_user, db=db,
    )
    assert res["total"] == 1
    assert res["items"][0]["status"] == "Ended"


def test_rent_roll_status_filter(db, org, landlord_user, landlord_membership, property, unit, tenant_record):
    """The Reports Lease Status filter: only leases with that status."""
    landlord_membership.role.name = "LANDLORD"
    _lease(db, org, unit, tenant_record, "ended", date(2025, 1, 1), date(2025, 12, 31))
    _lease(db, org, unit, tenant_record, "active", date(2026, 1, 1), None)

    def run(status):
        return rent_roll(
            property_id=None, active_only=True, search=None,
            limit=25, offset=0, current_user=landlord_user, db=db, status=status,
        )

    assert run(None)["total"] == 2
    ended = run("ended")
    assert ended["total"] == 1
    assert ended["items"][0]["status"] == "Ended"
    assert run("active")["total"] == 1
    assert run("terminated")["total"] == 0
