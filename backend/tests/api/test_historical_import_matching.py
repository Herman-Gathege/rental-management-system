"""Historical import — existing-lease matching and split M-Pesa references
(fixes of 21 Dec 2026).

Workbooks are built in memory with openpyxl and passed straight to the
service, following the direct-call pattern of the other API tests.
"""
import io
import uuid
from datetime import date

import openpyxl
import pytest
from sqlalchemy.orm import Session

from app.core.roles import LANDLORD
from app.models.charge import Charge
from app.models.lease import Lease
from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.property import Property
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.unit import Unit
from app.models.users import User
from app.services import historical_import_service as hist

CUTOFF = date(2026, 11, 30)


def _id():
    return str(uuid.uuid4())


def _workbook(leases, payments=()):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Leases"
    ws.append(hist.LEASE_HEADERS)
    for row in leases:
        ws.append(row)
    ps = wb.create_sheet("Payments")
    ps.append(hist.PAYMENT_HEADERS)
    for row in payments:
        ps.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@pytest.fixture
def world(db: Session):
    org = Organization(id=_id(), name="History Org", owner_id=_id())
    db.add(org)
    role = Role(id=_id(), name=LANDLORD)
    db.add(role)
    db.flush()
    landlord = User(id=_id(), email="landlord@history.test", full_name="Landlord", password_hash="x")
    db.add(landlord)
    db.add(OrganizationMember(id=_id(), user_id=landlord.id, organization_id=org.id, role_id=role.id))
    prop = Property(id=_id(), organization_id=org.id, name="AlphaOne", address="1 Rd",
                    city="Bungoma", country="Kenya")
    db.add(prop)
    db.flush()
    c4 = Unit(id=_id(), property_id=prop.id, name="C4", rent_amount=12000, is_active=True)
    a4 = Unit(id=_id(), property_id=prop.id, name="A4", rent_amount=12000, is_active=True)
    db.add_all([c4, a4])
    mabeta = Tenant(id=_id(), organization_id=org.id, full_name="Mabeta Eric Machogu", phone="+254711000001")
    other = Tenant(id=_id(), organization_id=org.id, full_name="Someone Else", phone="+254711000002")
    db.add_all([mabeta, other])
    db.flush()
    # Lease typed into AlphaOne as starting 1 Jan 2026 (really 1 Dec 2025).
    lease = Lease(id=_id(), organization_id=org.id, unit_id=c4.id, tenant_id=mabeta.id,
                  start_date=date(2026, 1, 1), end_date=date(2027, 12, 31),
                  move_in_date=date(2026, 1, 1), rent_amount=12000, status="active")
    db.add(lease)
    db.flush()
    return dict(org=org, landlord=landlord, c4=c4, a4=a4, mabeta=mabeta, lease=lease)


def test_same_tenant_earlier_start_matches_existing_lease(db: Session, world):
    content = _workbook([["L012", "Mabeta Eric Machogu", "0711000001", "", "AlphaOne", "C4",
                          "2025-12-01", "", 12000, 0, 1]])
    preview = hist.build_preview(db, world["org"].id, content, CUTOFF)
    row = preview["leases"][0]
    assert row["status"] == "ready", row["errors"]
    assert row["action"] == "Existing lease — move start back, add history"

    hist.commit_import(db, world["org"].id, world["landlord"].id, content, CUTOFF)
    db.refresh(world["lease"])
    assert world["lease"].start_date == date(2025, 12, 1)
    assert world["lease"].move_in_date == date(2025, 12, 1)
    assert db.query(Lease).filter(Lease.unit_id == world["c4"].id).count() == 1
    dec = db.query(Charge).filter(Charge.lease_id == world["lease"].id,
                                  Charge.billing_month == date(2025, 12, 1)).count()
    assert dec == 1


def test_different_tenant_overlap_is_still_an_error(db: Session, world):
    content = _workbook([["L099", "Someone Else", "0711000002", "", "AlphaOne", "C4",
                          "2025-12-01", "", 12000, 0, 1]])
    row = hist.build_preview(db, world["org"].id, content, CUTOFF)["leases"][0]
    assert row["status"] == "error"
    assert "overlaps an existing lease" in row["errors"][0]


def _split_file(rent_type="rent"):
    return _workbook(
        [["L004", "Brenda Nafula Wakoli", "0711000003", "", "AlphaOne", "A4",
          "2026-08-01", "", 12000, 12000, 1]],
        [["L004", "2026-08-01", 12000, "deposit", "mpesa", "UK7NT1BCZA"],
         ["L004", "2026-08-01", 36000, rent_type, "mpesa", "UK7NT1BCZA"]],
    )


def test_one_reference_split_into_deposit_and_rent_is_allowed(db: Session, world):
    preview = hist.build_preview(db, world["org"].id, _split_file(), CUTOFF)
    assert [p["status"] for p in preview["payments"]] == ["ready", "ready"]
    assert preview["summary"]["error_count"] == 0


def test_same_reference_same_type_is_still_an_error(db: Session, world):
    preview = hist.build_preview(db, world["org"].id, _split_file(rent_type="deposit"), CUTOFF)
    assert preview["payments"][1]["status"] == "error"


def test_reupload_after_split_import_skips_both_parts(db: Session, world):
    content = _split_file()
    hist.commit_import(db, world["org"].id, world["landlord"].id, content, CUTOFF)
    preview = hist.build_preview(db, world["org"].id, content, CUTOFF)
    assert preview["summary"]["error_count"] == 0
    assert [p["status"] for p in preview["payments"]] == ["duplicate", "duplicate"]
