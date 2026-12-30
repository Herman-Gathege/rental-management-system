# backend/app/api/routes/expense_reports.py
#
# Dec 2026 role scoping: every report is already limited to the caller's
# properties (resolve_scope: landlord all, finance / PM assigned, tenants 403).
# Reports that show rent income, balances or profit — rent roll, collection,
# profit by property, NOI and their CSVs — are now landlord + finance only.
# Property managers keep the expense reports (their dashboard uses them),
# matching the rule that managers never see income.
#
# Dec 2026 (Item C follow-up): the rent roll now honours the Reports page's
# Lease Status filter (active / ended / terminated / transferred). The
# frontend always sent `status`, but the route ignored it, so the filter did
# nothing. Applied before search and pagination, and on the CSV too.
#
# Dec 2026: the rent roll also takes start_date / end_date — it keeps leases
# that were running at any point in that range (started on or before the
# end, and not ended before the start; open-ended leases count as running).
import csv
import io
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.services import expense_report_service
from app.core.roles import LANDLORD, FINANCE

router = APIRouter(prefix="/reports", tags=["Reports"])


def get_user_org(user: User, db: Session):
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    return membership


def _scope(db: Session, current_user: User, membership: OrganizationMember, property_id: str):
    """Resolve the role scope and apply an optional single-property filter."""
    scope = expense_report_service.resolve_scope(db, current_user, membership)
    return expense_report_service.narrow_scope(scope, property_id)


def _require_money_view(membership: OrganizationMember):
    role = membership.role.name if membership.role else None
    if role not in (LANDLORD, FINANCE):
        raise HTTPException(status_code=403, detail="Only a landlord or finance user can view income reports")


def _filter_status(rows: list, status: Optional[str]) -> list:
    """Keep rent-roll rows whose lease status matches (case-insensitive).
    Rows carry the display status ("Active", "Ended", …)."""
    if not status or not status.strip():
        return rows
    wanted = status.strip().lower()
    return [r for r in rows if str(r.get("status") or "").lower() == wanted]


def _filter_period(rows: list, start_date: Optional[date], end_date: Optional[date]) -> list:
    """Keep rent-roll rows whose lease overlaps [start_date, end_date].
    Rows carry lease_start / lease_end as ISO dates (lease_end None = open)."""
    if not start_date and not end_date:
        return rows
    start = start_date.isoformat() if start_date else None
    end = end_date.isoformat() if end_date else None
    kept = []
    for r in rows:
        lease_start = r.get("lease_start")
        lease_end = r.get("lease_end")
        if end and lease_start and lease_start > end:
            continue  # starts after the period
        if start and lease_end and lease_end < start:
            continue  # ended before the period
        kept.append(r)
    return kept


def _csv_response(rows: list, columns: list, filename: str) -> StreamingResponse:
    """Stream a list[dict] as a CSV download.
    columns = list of (dict_key, header_label) tuples in output order."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([label for _key, label in columns])
    for r in rows:
        writer.writerow([r.get(key, "") for key, _label in columns])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ─── Expense reports ───

@router.get("/expenses/summary")
def expenses_summary(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.expense_summary(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


@router.get("/expenses/by-category")
def expenses_by_category(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.expenses_by_category(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


@router.get("/expenses/by-vendor")
def expenses_by_vendor(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.expenses_by_vendor(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


@router.get("/expenses/monthly")
def monthly_expenses(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.monthly_expenses(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


# ─── Profitability ───

@router.get("/profit-by-property")
def profit_by_property(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    _require_money_view(membership)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.profit_by_property(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


@router.get("/noi")
def noi(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    _require_money_view(membership)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.noi_summary(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


# ═══════════════════════════════════════════════════════════════════════
# Sprint 6.2 (#1) — Landlord reports (JSON + CSV)
# ═══════════════════════════════════════════════════════════════════════

@router.get("/rent-roll")
def rent_roll(
    property_id: str = Query(None),
    active_only: bool = Query(True),
    search: str = Query(None),
    limit: int = Query(None, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    # Plain None defaults (still query params) so tests calling the route
    # function directly don't need to pass them.
    status: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
):
    membership = get_user_org(current_user, db)
    _require_money_view(membership)
    property_ids = _scope(db, current_user, membership, property_id)

    rows = expense_report_service.rent_roll(
        db,
        org_id=membership.organization_id,
        property_ids=property_ids,
        active_only=active_only,
    )
    rows = _filter_status(rows, status)
    rows = _filter_period(rows, start_date, end_date)

    # Full-dataset search (Group D): filter the complete scoped result set by
    # tenant, property, unit, lease period and status before paginating.
    if search and search.strip():
        q = search.strip().lower()
        rows = [
            r
            for r in rows
            if any(
                q in str(r.get(field) or "").lower()
                for field in (
                    "tenant_name",
                    "property_name",
                    "unit_name",
                    "lease_period",
                    "status",
                )
            )
        ]

    # Pagination (Group D): envelope when `limit` is given, bare list otherwise
    # so existing callers keep working.
    if limit is not None:
        total = len(rows)
        return {
            "items": rows[offset : offset + limit],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    return rows


@router.get("/rent-roll/csv")
def rent_roll_csv(
    property_id: str = Query(None),
    active_only: bool = Query(True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
):
    membership = get_user_org(current_user, db)
    _require_money_view(membership)
    property_ids = _scope(db, current_user, membership, property_id)

    rows = expense_report_service.rent_roll(
        db,
        org_id=membership.organization_id,
        property_ids=property_ids,
        active_only=active_only,
    )
    rows = _filter_status(rows, status)
    rows = _filter_period(rows, start_date, end_date)

    columns = [
        ("tenant_name", "Tenant"),
        ("property_unit", "Property / Unit"),
        ("monthly_rent", "Monthly Rent"),
        ("deposit_held", "Deposit Held"),
        ("deposit_owed", "Deposit Owed"),
        ("balance", "Outstanding Rent"),
        ("other_outstanding", "Other Outstanding"),
        ("total_outstanding", "Total Outstanding"),
        ("balance_status", "Balance Status"),
        ("status", "Status"),
        ("lease_period", "Lease Period"),
    ]

    return _csv_response(rows, columns, "rent_roll.csv")

@router.get("/collection")
def collection(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    _require_money_view(membership)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.collection_report(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


@router.get("/collection/csv")
def collection_csv(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    _require_money_view(membership)
    property_ids = _scope(db, current_user, membership, property_id)
    rows = expense_report_service.collection_report(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )
    columns = [
        ("property_name", "Property"), ("expected_rent", "Expected Rent"),
        ("collected", "Collected"), ("outstanding", "Outstanding"),
        ("collection_rate", "Collection Rate %"),
    ]
    return _csv_response(rows, columns, "collection_report.csv")


@router.get("/vendor")
def vendor(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    property_ids = _scope(db, current_user, membership, property_id)
    return expense_report_service.vendor_report(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )


@router.get("/vendor/csv")
def vendor_csv(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    property_ids = _scope(db, current_user, membership, property_id)
    rows = expense_report_service.vendor_report(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )
    columns = [
        ("vendor_name", "Vendor"), ("invoices", "Invoices"),
        ("total_billed", "Total Billed"), ("total_paid", "Total Paid"),
        ("outstanding", "Outstanding"), ("average_cost", "Average Cost"),
    ]
    return _csv_response(rows, columns, "vendor_report.csv")


@router.get("/profit-by-property/csv")
def profit_by_property_csv(
    property_id: str = Query(None),
    start_date: date = Query(None),
    end_date: date = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_user_org(current_user, db)
    _require_money_view(membership)
    property_ids = _scope(db, current_user, membership, property_id)
    rows = expense_report_service.profit_by_property(
        db, org_id=membership.organization_id, property_ids=property_ids,
        start_date=start_date, end_date=end_date,
    )
    columns = [
        ("property_name", "Property"), ("income", "Income"),
        ("expenses", "Expenses"), ("profit", "Profit (NOI)"),
    ]
    return _csv_response(rows, columns, "profit_by_property.csv")
