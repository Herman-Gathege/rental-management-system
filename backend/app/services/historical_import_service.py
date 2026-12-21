"""
Historical data import — Sprint 7.5 (Dec 2026), workstream A.

Imports a landlord's past rental history (former + current tenants, dated
lease periods, generated monthly rent charges, deposits and payments) from
the AlphaOne historical template (.xlsx with "Leases" and "Payments" sheets).

Agreed rules (Herman / Anne, 2 Dec 2026):
  1. Our own template, not the landlord's raw workbook.
  2. Rent charges are GENERATED from lease terms — one per billing month from
     move-in up to min(lease end, cut-off). Shown in preview before commit.
  3. Cut-off is an input (default 30 Nov 2026); live billing starts after it.
  4. A person already in AlphaOne (matched by phone) is REUSED, never duplicated.

Safety rules (from the delivery brief):
  - A unit is an asset, a tenant a person, a lease the dated link. Each
    occupancy period is its own lease. A current tenant is never overwritten.
  - Properties and units must already exist — mapped by name, never created.
  - Overlapping leases on the same unit are rejected (file vs file and
    file vs existing AlphaOne leases).
  - Payments must say rent or deposit explicitly — never inferred.
  - Rent and deposit stay in separate pools (billing_service settles them).
  - Re-uploading the same file is idempotent: leases matched by
    (unit, tenant, start_date); rent charges skipped if the month already
    has one; payments skipped by reference, or by (lease, date, amount, type)
    when there's no reference.
  - All-or-nothing: commit refuses if ANY row has an error. One transaction.
  - No WhatsApp / email notifications are sent from this module.
  - Money is Decimal throughout.

Dec 2026 fixes (21 Dec):
  - An existing lease is matched when the SAME tenant has a lease on the SAME
    unit whose dates overlap the file's (before: only an exact start date
    matched, so a lease typed into AlphaOne as starting 1 Jan while the file
    said 1 Dec was rejected as "overlaps an existing lease").
      * File starts earlier → the AlphaOne lease's start (and move-in) date
        moves back to the file's date and the missing months are billed.
      * File starts later → AlphaOne's start is kept; history is added.
    Overlap with a DIFFERENT tenant's lease is still an error.
  - One M-Pesa reference may appear on two rows of the same lease when they
    are different payment types (one payment split into deposit + rent).
    Same reference + same type, or the same reference on another lease, is
    still an error. Re-uploads skip payments already imported (by reference
    and type).

The module never commits — the route handler does, after audit logging.
"""
from __future__ import annotations

import calendar
import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.encryption import blind_index
from app.models.charge import Charge
from app.models.lease import Lease
from app.models.payment import Payment
from app.models.property import Property
from app.models.tenant import Tenant
from app.models.unit import Unit
from app.services.billing_service import recompute_lease_settlement
from app.services.inspection_service import create_inspection_for_lease


# ─── Template definition ─────────────────────────────────────────────────

LEASE_HEADERS = [
    "lease_ref",
    "tenant_name",
    "phone",
    "email",
    "property_name",
    "unit",
    "start_date",
    "end_date",
    "rent_amount",
    "deposit_amount",
    "billing_day",
]
LEASE_REQUIRED = {
    "lease_ref", "tenant_name", "phone", "property_name", "unit",
    "start_date", "rent_amount",
}

PAYMENT_HEADERS = [
    "lease_ref",
    "payment_date",
    "amount",
    "payment_type",
    "payment_method",
    "reference",
]
PAYMENT_REQUIRED = {"lease_ref", "payment_date", "amount", "payment_type"}

VALID_PAYMENT_TYPES = {"rent", "deposit"}
VALID_PAYMENT_METHODS = {"mpesa", "cash", "bank"}
DEFAULT_PAYMENT_METHOD = "mpesa"

FAR_FUTURE = date(9999, 12, 31)
CENT = Decimal("0.01")


class ImportFileError(Exception):
    """Whole-file problem (wrong format, missing sheet/columns). → HTTP 400."""


class ImportBlocked(Exception):
    """Commit attempted while the file still has row errors. → HTTP 400."""


# ─── Small parsing helpers ───────────────────────────────────────────────

def _norm_header(h) -> str:
    return (
        str(h or "")
        .strip()
        .lower()
        .replace("*", "")
        .replace(" ", "_")
        .strip("_")
    )


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _parse_date(v) -> Optional[date]:
    """Accepts Excel date cells, YYYY-MM-DD, DD/MM/YYYY and DD-MM-YYYY."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"'{s}' is not a valid date (use YYYY-MM-DD or DD/MM/YYYY)")


def _parse_money(v, field_name: str, required: bool) -> Optional[Decimal]:
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise ValueError(f"{field_name} is required")
        return None
    try:
        if isinstance(v, (int, float)):
            amt = Decimal(str(v))
        else:
            cleaned = re.sub(r"(?i)kes|ksh|,|\s", "", str(v))
            amt = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        raise ValueError(f"'{v}' is not a valid amount for {field_name}")
    if amt < 0:
        raise ValueError(f"{field_name} cannot be negative")
    return amt.quantize(CENT, rounding=ROUND_HALF_UP)


def _parse_billing_day(v) -> int:
    s = _text(v)
    if not s:
        return 1
    try:
        d = int(Decimal(s))
    except (InvalidOperation, ValueError):
        raise ValueError(f"'{s}' is not a valid billing_day")
    if d < 1 or d > 31:
        raise ValueError("billing_day must be between 1 and 31")
    return d


def _normalize_phone(raw) -> Optional[str]:
    """Return a Kenyan number in E.164 (+2547XXXXXXXX), or None if unusable.
    Handles Excel number cells that lost the leading zero (712345678)."""
    digits = re.sub(r"\D", "", _text(raw))
    if not digits:
        return None
    if digits.startswith("254") and len(digits) == 12:
        return "+" + digits
    if digits.startswith("0") and len(digits) == 10:
        return "+254" + digits[1:]
    if len(digits) == 9 and digits[0] in "71":
        return "+254" + digits
    return None


def _phone_hash_candidates(e164: str) -> list[str]:
    """Blind-index every common spelling of the same number, so a tenant
    stored as 0712…, 254712… or +254712… is still found."""
    local9 = e164[-9:]
    forms = {e164, e164[1:], "0" + local9, local9}
    return [h for h in (blind_index(f) for f in forms) if h]


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_month(d: date) -> date:
    return date(d.year + (d.month // 12), d.month % 12 + 1, 1)


def _due_date(month: date, billing_day: int) -> date:
    last = calendar.monthrange(month.year, month.month)[1]
    return month.replace(day=min(billing_day, last))


def _money_str(d: Optional[Decimal]) -> str:
    return str((d or Decimal("0")).quantize(CENT))


# ─── Workbook loading ────────────────────────────────────────────────────

def _sheet_rows(ws) -> tuple[list[str], list[dict]]:
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return [], []
    headers = [_norm_header(h) for h in rows[0]]
    data = []
    for idx, r in enumerate(rows[1:], start=2):
        if r is None or all(v is None or str(v).strip() == "" for v in r):
            continue
        d = {}
        for i, h in enumerate(headers):
            if h and i < len(r):
                d[h] = r[i]
        d["_row"] = idx
        data.append(d)
    return headers, data


def _load_workbook(content: bytes):
    if not content.startswith(b"PK"):
        raise ImportFileError(
            "Historical import needs an Excel (.xlsx) file based on the "
            "AlphaOne historical template."
        )
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception:
        raise ImportFileError("Could not open the Excel file. Is it a valid .xlsx?")

    sheets = {ws.title.strip().lower(): ws for ws in wb.worksheets}
    for name in ("leases", "payments"):
        if name not in sheets:
            raise ImportFileError(
                f"The workbook has no '{name.title()}' sheet. "
                "Download the historical template and keep its sheet names."
            )

    lease_headers, lease_rows = _sheet_rows(sheets["leases"])
    pay_headers, pay_rows = _sheet_rows(sheets["payments"])

    missing = LEASE_REQUIRED - set(lease_headers)
    if missing:
        raise ImportFileError(
            f"Leases sheet is missing column(s): {', '.join(sorted(missing))}"
        )
    if pay_rows:
        missing = PAYMENT_REQUIRED - set(pay_headers)
        if missing:
            raise ImportFileError(
                f"Payments sheet is missing column(s): {', '.join(sorted(missing))}"
            )
    if not lease_rows:
        raise ImportFileError("The Leases sheet has no data rows.")
    return lease_rows, pay_rows


# ─── Plan objects ────────────────────────────────────────────────────────

@dataclass
class LeasePlan:
    row: int
    lease_ref: str
    ref_key: str
    tenant_name: str = ""
    phone: Optional[str] = None
    email: Optional[str] = None
    property_name: str = ""
    unit_name: str = ""
    unit_id: Optional[str] = None
    start: Optional[date] = None
    end: Optional[date] = None
    rent: Optional[Decimal] = None
    deposit: Decimal = Decimal("0.00")
    billing_day: int = 1
    status: str = ""                      # "ended" | "active"
    existing_tenant_id: Optional[str] = None
    existing_tenant_name: Optional[str] = None
    existing_lease_id: Optional[str] = None
    # Set when the matched AlphaOne lease starts later than the file's
    # start_date: commit moves that lease's start back to `start`.
    backdate_existing: bool = False
    charge_months: list = field(default_factory=list)   # [(billing_month, due_date)]
    create_deposit_charge: bool = False
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    # Totals from the Payments sheet, for preview
    file_rent_paid: Decimal = Decimal("0.00")
    file_deposit_paid: Decimal = Decimal("0.00")

    @property
    def effective_end(self) -> date:
        return self.end or FAR_FUTURE

    @property
    def unit_label(self) -> str:
        return f"{self.unit_name} @ {self.property_name}" if self.unit_name else ""


@dataclass
class PaymentPlan:
    row: int
    lease_ref: str
    lease: Optional[LeasePlan] = None
    payment_date: Optional[date] = None
    amount: Optional[Decimal] = None
    payment_type: str = ""
    method: str = DEFAULT_PAYMENT_METHOD
    reference: Optional[str] = None
    duplicate: bool = False
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


@dataclass
class ImportPlan:
    cutoff: date
    leases: list
    payments: list
    new_tenant_keys: dict      # phone_e164 -> (full_name, email)

    @property
    def error_count(self) -> int:
        return sum(1 for l in self.leases if l.errors) + sum(
            1 for p in self.payments if p.errors
        )


# ─── Analysis (shared by preview and commit) ─────────────────────────────

def _analyze(db: Session, org_id: str, content: bytes, cutoff: date) -> ImportPlan:
    lease_rows, pay_rows = _load_workbook(content)

    # ── Reference data (all org-scoped) ──
    property_by_name = {
        (n or "").strip().lower(): pid
        for (pid, n) in db.query(Property.id, Property.name)
        .filter(Property.organization_id == org_id).all()
    }
    unit_by_key = {}
    for (uid, pid, uname) in (
        db.query(Unit.id, Unit.property_id, Unit.name)
        .join(Property, Property.id == Unit.property_id)
        .filter(Property.organization_id == org_id).all()
    ):
        unit_by_key[(pid, (uname or "").strip().lower())] = uid

    tenant_by_hash = {}
    tenant_email_hashes = {}
    for (tid, tname, ph, aph, eh) in (
        db.query(Tenant.id, Tenant.full_name, Tenant.phone_hash,
                 Tenant.alternative_phone_hash, Tenant.email_hash)
        .filter(Tenant.organization_id == org_id).all()
    ):
        for h in (ph, aph):
            if h:
                tenant_by_hash[h] = (tid, tname)
        if eh:
            tenant_email_hashes[eh] = tid

    leases_by_unit: dict[str, list] = {}
    for (lid, uid, tid, ls, le, lst) in (
        db.query(Lease.id, Lease.unit_id, Lease.tenant_id, Lease.start_date,
                 Lease.end_date, Lease.status)
        .filter(Lease.organization_id == org_id).all()
    ):
        if le:
            eff_end = le
        elif lst == "active":
            eff_end = FAR_FUTURE
        else:
            eff_end = ls  # ended without a recorded end date — treat as a point
        leases_by_unit.setdefault(uid, []).append(
            {"id": lid, "tenant_id": tid, "start": ls, "end": eff_end, "status": lst}
        )

    existing_rent_months = {
        (lid, bm)
        for (lid, bm) in db.query(Charge.lease_id, Charge.billing_month)
        .filter(Charge.organization_id == org_id, Charge.charge_type == "rent").all()
    }
    existing_deposit_leases = {
        lid for (lid,) in db.query(Charge.lease_id)
        .filter(Charge.organization_id == org_id, Charge.charge_type == "deposit").all()
    }
    # (reference, payment_type) pairs already in AlphaOne. Keyed by type too,
    # so a split payment (deposit + rent under one M-Pesa code) is recognised
    # part by part on re-upload.
    existing_refs = {
        ((r or "").strip().upper(), (pt or "rent"))
        for (r, pt) in db.query(Payment.reference, Payment.payment_type)
        .filter(Payment.organization_id == org_id, Payment.reference.isnot(None)).all()
        if r
    }
    existing_pay_sigs = set()
    for (lid, pd, amt, pt) in (
        db.query(Payment.lease_id, Payment.payment_date, Payment.amount, Payment.payment_type)
        .filter(Payment.organization_id == org_id).all()
    ):
        pdate = pd.date() if isinstance(pd, datetime) else pd
        existing_pay_sigs.add(
            (lid, pdate, Decimal(str(amt)).quantize(CENT), (pt or "rent"))
        )

    landlord_local9 = set()
    from app.models.users import User
    from app.models.role import Role
    from app.models.organization_member import OrganizationMember
    from app.core.roles import LANDLORD
    for (raw,) in (
        db.query(User.phone)
        .join(OrganizationMember, OrganizationMember.user_id == User.id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .filter(OrganizationMember.organization_id == org_id,
                Role.name == LANDLORD, User.phone.isnot(None)).all()
    ):
        digits = re.sub(r"\D", "", raw or "")
        if len(digits) >= 9:
            landlord_local9.add(digits[-9:])

    # ── Leases sheet ──
    leases: list[LeasePlan] = []
    by_ref: dict[str, LeasePlan] = {}
    new_tenant_keys: dict[str, tuple] = {}
    file_ranges_by_unit: dict[str, list] = {}

    for r in lease_rows:
        ref = _text(r.get("lease_ref"))
        lp = LeasePlan(row=r["_row"], lease_ref=ref, ref_key=ref.upper())
        leases.append(lp)

        if not ref:
            lp.errors.append("lease_ref is required")
        elif lp.ref_key in by_ref:
            lp.errors.append(f"lease_ref '{ref}' is used twice (also row {by_ref[lp.ref_key].row})")
        else:
            by_ref[lp.ref_key] = lp

        lp.tenant_name = _text(r.get("tenant_name"))
        if not lp.tenant_name:
            lp.errors.append("tenant_name is required")

        raw_phone = _text(r.get("phone"))
        lp.phone = _normalize_phone(raw_phone)
        if not raw_phone:
            lp.errors.append("phone is required")
        elif not lp.phone:
            lp.errors.append(f"phone '{raw_phone}' is not a valid Kenyan number")
        elif lp.phone[-9:] in landlord_local9:
            lp.errors.append("this phone number belongs to a landlord in your organization")

        lp.email = _text(r.get("email")).lower() or None

        lp.property_name = _text(r.get("property_name"))
        lp.unit_name = _text(r.get("unit"))
        if not lp.property_name:
            lp.errors.append("property_name is required")
        if not lp.unit_name:
            lp.errors.append("unit is required")
        if lp.property_name and lp.unit_name:
            pid = property_by_name.get(lp.property_name.lower())
            if not pid:
                lp.errors.append(f"no property named '{lp.property_name}' in your organization")
            else:
                lp.unit_id = unit_by_key.get((pid, lp.unit_name.lower()))
                if not lp.unit_id:
                    lp.errors.append(f"no unit '{lp.unit_name}' in property '{lp.property_name}'")

        try:
            lp.start = _parse_date(r.get("start_date"))
            if not lp.start:
                lp.errors.append("start_date is required")
        except ValueError as e:
            lp.errors.append(f"start_date: {e}")
        try:
            lp.end = _parse_date(r.get("end_date"))
        except ValueError as e:
            lp.errors.append(f"end_date: {e}")

        try:
            lp.rent = _parse_money(r.get("rent_amount"), "rent_amount", required=True)
            if lp.rent is not None and lp.rent <= 0:
                lp.errors.append("rent_amount must be greater than 0")
        except ValueError as e:
            lp.errors.append(str(e))
        try:
            lp.deposit = _parse_money(r.get("deposit_amount"), "deposit_amount", required=False) or Decimal("0.00")
        except ValueError as e:
            lp.errors.append(str(e))
        try:
            lp.billing_day = _parse_billing_day(r.get("billing_day"))
        except ValueError as e:
            lp.errors.append(str(e))

        if lp.start and lp.start > cutoff:
            lp.errors.append(
                f"start_date {lp.start} is after the cut-off {cutoff} — this is not history; "
                "add it as a normal lease instead"
            )
        if lp.start and lp.end and lp.end < lp.start:
            lp.errors.append("end_date is before start_date")

        if lp.end and lp.end <= cutoff:
            lp.status = "ended"
        else:
            lp.status = "active"

        if lp.errors:
            continue

        # ── Tenant resolution: reuse by phone, else one new person per phone ──
        match = None
        for h in _phone_hash_candidates(lp.phone):
            if h in tenant_by_hash:
                match = tenant_by_hash[h]
                break
        if match:
            lp.existing_tenant_id, lp.existing_tenant_name = match
            if (lp.existing_tenant_name or "").strip().lower() != lp.tenant_name.lower():
                lp.warnings.append(
                    f"phone matches existing tenant '{lp.existing_tenant_name}' — "
                    "history will be attached to that person"
                )
        else:
            if lp.phone in new_tenant_keys:
                first_name = new_tenant_keys[lp.phone][0]
                if first_name.lower() != lp.tenant_name.lower():
                    lp.warnings.append(
                        f"same phone as '{first_name}' earlier in the file — treated as the same person"
                    )
            else:
                if lp.email and blind_index(lp.email) in tenant_email_hashes:
                    lp.errors.append("email is already used by another tenant in your organization")
                    continue
                new_tenant_keys[lp.phone] = (lp.tenant_name, lp.email)

        # ── Match an existing lease (idempotency / current tenant back-history) ──
        unit_existing = leases_by_unit.get(lp.unit_id, [])
        if lp.existing_tenant_id:
            # 1. Exact start date (re-upload of the same file).
            for ex in unit_existing:
                if ex["tenant_id"] == lp.existing_tenant_id and ex["start"] == lp.start:
                    lp.existing_lease_id = ex["id"]
                    break
            # 2. Same tenant, same unit, overlapping dates = the same tenancy
            #    with a different start date in AlphaOne.
            if not lp.existing_lease_id:
                for ex in unit_existing:
                    if (
                        ex["tenant_id"] == lp.existing_tenant_id
                        and lp.start <= ex["end"]
                        and ex["start"] <= lp.effective_end
                    ):
                        lp.existing_lease_id = ex["id"]
                        if lp.start < ex["start"]:
                            lp.backdate_existing = True
                            lp.warnings.append(
                                f"this tenant's lease in AlphaOne starts {ex['start']}; its start "
                                f"date will move back to {lp.start} and the earlier months will be billed"
                            )
                        else:
                            lp.warnings.append(
                                f"this tenant's lease in AlphaOne already starts {ex['start']}; "
                                f"that start date is kept and history from {lp.start} is added"
                            )
                        break

        # ── Overlap checks ──
        for ex in unit_existing:
            if ex["id"] == lp.existing_lease_id:
                continue
            if lp.start <= ex["end"] and ex["start"] <= lp.effective_end:
                end_txt = "ongoing" if ex["end"] == FAR_FUTURE else str(ex["end"])
                lp.errors.append(
                    f"overlaps an existing lease on this unit ({ex['start']} → {end_txt})"
                )
                break
        if not lp.errors:
            for (o_start, o_end, o_row) in file_ranges_by_unit.get(lp.unit_id, []):
                if lp.start <= o_end and o_start <= lp.effective_end:
                    lp.errors.append(f"overlaps the lease on row {o_row} for the same unit")
                    break
        if lp.errors:
            continue
        file_ranges_by_unit.setdefault(lp.unit_id, []).append(
            (lp.start, lp.effective_end, lp.row)
        )

        # ── Generated rent charges: move-in month, then each billing day ──
        #    that falls on or before min(end, cutoff). Full months only.
        last_day = min(lp.effective_end, cutoff)
        month = _month_start(lp.start)
        first = True
        while month <= _month_start(last_day):
            due = _due_date(month, lp.billing_day)
            include = first or due <= last_day
            if include:
                if first and due < lp.start:
                    due = lp.start
                key_lease = lp.existing_lease_id
                if not (key_lease and (key_lease, month) in existing_rent_months):
                    lp.charge_months.append((month, due))
            first = False
            month = _add_month(month)

        if lp.start.day != lp.billing_day:
            lp.warnings.append(
                "move-in month is charged as a full month (no proration)"
            )
        if lp.existing_lease_id and not lp.charge_months:
            lp.warnings.append("existing lease already has all rent charges up to the cut-off")

        lp.create_deposit_charge = (
            lp.deposit > 0
            and not lp.existing_lease_id
        )
        if lp.existing_lease_id and lp.deposit > 0 and lp.existing_lease_id not in existing_deposit_leases:
            lp.warnings.append(
                "existing lease has no deposit charge in AlphaOne — deposit_amount from the file is ignored"
            )

    # ── Payments sheet ──
    payments: list[PaymentPlan] = []
    seen_refs: dict[str, tuple] = {}   # reference -> (row, lease ref_key, {types})
    seen_sigs: dict[tuple, int] = {}

    for r in pay_rows:
        ref_txt = _text(r.get("lease_ref"))
        pp = PaymentPlan(row=r["_row"], lease_ref=ref_txt)
        payments.append(pp)

        lp = by_ref.get(ref_txt.upper()) if ref_txt else None
        if not ref_txt:
            pp.errors.append("lease_ref is required")
        elif not lp:
            pp.errors.append(f"lease_ref '{ref_txt}' is not on the Leases sheet")
        elif lp.errors:
            pp.errors.append(f"its lease (Leases row {lp.row}) has errors — fix that first")
        pp.lease = lp

        try:
            pp.payment_date = _parse_date(r.get("payment_date"))
            if not pp.payment_date:
                pp.errors.append("payment_date is required")
        except ValueError as e:
            pp.errors.append(f"payment_date: {e}")

        try:
            pp.amount = _parse_money(r.get("amount"), "amount", required=True)
            if pp.amount is not None and pp.amount <= 0:
                pp.errors.append("amount must be greater than 0")
        except ValueError as e:
            pp.errors.append(str(e))

        pp.payment_type = _text(r.get("payment_type")).lower()
        if not pp.payment_type:
            pp.errors.append("payment_type is required — enter 'rent' or 'deposit' (it is never guessed)")
        elif pp.payment_type not in VALID_PAYMENT_TYPES:
            pp.errors.append(f"payment_type '{pp.payment_type}' must be 'rent' or 'deposit'")

        method = _text(r.get("payment_method")).lower()
        if method:
            if method in ("m-pesa", "m pesa"):
                method = "mpesa"
            if method not in VALID_PAYMENT_METHODS:
                pp.errors.append(f"payment_method '{method}' must be mpesa, cash or bank")
            pp.method = method

        ref = _text(r.get("reference")).upper() or None
        pp.reference = ref

        if pp.errors:
            continue

        if pp.payment_date > cutoff:
            pp.errors.append(f"payment_date {pp.payment_date} is after the cut-off {cutoff}")
            continue
        if pp.payment_type == "deposit" and lp.deposit <= 0 and not lp.existing_lease_id:
            pp.errors.append("deposit payment on a lease with no deposit_amount — set deposit_amount on the lease row")
            continue

        if pp.payment_date < lp.start - timedelta(days=90) or pp.payment_date > min(lp.effective_end, cutoff) + timedelta(days=60):
            pp.warnings.append("payment date is well outside this lease's period — check the lease_ref")

        if ref:
            if (ref, pp.payment_type) in existing_refs:
                pp.duplicate = True
            elif ref in seen_refs:
                first_row, first_lease, types = seen_refs[ref]
                if first_lease != lp.ref_key:
                    pp.errors.append(
                        f"reference {ref} is also used on row {first_row} for a different lease"
                    )
                    continue
                if pp.payment_type in types:
                    pp.errors.append(
                        f"reference {ref} appears twice in the file as {pp.payment_type} (also row {first_row})"
                    )
                    continue
                # Same M-Pesa payment split into deposit + rent: allowed.
                types.add(pp.payment_type)
                pp.warnings.append(
                    f"reference {ref} is shared with row {first_row} — treated as one payment split into deposit and rent"
                )
            else:
                seen_refs[ref] = (pp.row, lp.ref_key, {pp.payment_type})
        else:
            if lp.existing_lease_id and (
                lp.existing_lease_id, pp.payment_date, pp.amount, pp.payment_type
            ) in existing_pay_sigs:
                pp.duplicate = True
            else:
                sig = (lp.ref_key, pp.payment_date, pp.amount, pp.payment_type)
                if sig in seen_sigs:
                    pp.errors.append(
                        f"identical payment to row {seen_sigs[sig]} with no reference — "
                        "add a reference to tell them apart"
                    )
                    continue
                seen_sigs[sig] = pp.row

        if not pp.duplicate:
            if pp.payment_type == "rent":
                lp.file_rent_paid += pp.amount
            else:
                lp.file_deposit_paid += pp.amount

    for lp in leases:
        if not lp.errors and lp.deposit > 0 and lp.file_deposit_paid > lp.deposit:
            lp.warnings.append(
                f"deposit payments ({_money_str(lp.file_deposit_paid)}) exceed the deposit ({_money_str(lp.deposit)})"
            )

    return ImportPlan(cutoff=cutoff, leases=leases, payments=payments, new_tenant_keys=new_tenant_keys)


# ─── Preview ─────────────────────────────────────────────────────────────

def _lease_action(lp: LeasePlan) -> str:
    if lp.existing_lease_id and lp.backdate_existing:
        return "Existing lease — move start back, add history"
    if lp.existing_lease_id:
        return "Existing lease — add history"
    return "New ended lease" if lp.status == "ended" else "New active lease"


def build_preview(db: Session, org_id: str, content: bytes, cutoff: date) -> dict:
    plan = _analyze(db, org_id, content, cutoff)

    lease_rows = []
    for lp in plan.leases:
        charges_total = (lp.rent or Decimal("0")) * len(lp.charge_months)
        lease_rows.append({
            "sheet": "Leases",
            "row_number": lp.row,
            "lease_ref": lp.lease_ref,
            "tenant_name": lp.tenant_name,
            "phone": lp.phone or "",
            "tenant_match": "existing" if lp.existing_tenant_id else ("new" if lp.phone else ""),
            "unit": lp.unit_label,
            "start_date": lp.start.isoformat() if lp.start else "",
            "end_date": lp.end.isoformat() if lp.end else "",
            "lease_status": lp.status,
            "action": "" if lp.errors else _lease_action(lp),
            "rent_amount": _money_str(lp.rent) if lp.rent is not None else "",
            "deposit_amount": _money_str(lp.deposit),
            "rent_charges_count": len(lp.charge_months) if not lp.errors else 0,
            "rent_charges_total": _money_str(charges_total) if not lp.errors else "0.00",
            "rent_paid_in_file": _money_str(lp.file_rent_paid),
            "deposit_paid_in_file": _money_str(lp.file_deposit_paid),
            "status": "error" if lp.errors else "ready",
            "errors": lp.errors,
            "warnings": lp.warnings,
        })

    payment_rows = []
    for pp in plan.payments:
        if pp.errors:
            st = "error"
        elif pp.duplicate:
            st = "duplicate"
        else:
            st = "ready"
        payment_rows.append({
            "sheet": "Payments",
            "row_number": pp.row,
            "lease_ref": pp.lease_ref,
            "tenant_name": pp.lease.tenant_name if pp.lease else "",
            "payment_date": pp.payment_date.isoformat() if pp.payment_date else "",
            "amount": _money_str(pp.amount) if pp.amount is not None else "",
            "payment_type": pp.payment_type,
            "payment_method": pp.method,
            "reference": pp.reference or "",
            "status": st,
            "errors": pp.errors,
            "warnings": pp.warnings,
        })

    ok_leases = [l for l in plan.leases if not l.errors]
    new_payments = [p for p in plan.payments if not p.errors and not p.duplicate]
    summary = {
        "cutoff_date": cutoff.isoformat(),
        "error_count": plan.error_count,
        "warning_count": sum(len(l.warnings) for l in plan.leases) + sum(len(p.warnings) for p in plan.payments),
        "leases_total": len(plan.leases),
        "leases_new_ended": sum(1 for l in ok_leases if not l.existing_lease_id and l.status == "ended"),
        "leases_new_active": sum(1 for l in ok_leases if not l.existing_lease_id and l.status == "active"),
        "leases_existing": sum(1 for l in ok_leases if l.existing_lease_id),
        "tenants_new": len(plan.new_tenant_keys),
        "tenants_reused": len({l.existing_tenant_id for l in ok_leases if l.existing_tenant_id}),
        "rent_charges_count": sum(len(l.charge_months) for l in ok_leases),
        "rent_charges_total": _money_str(sum(((l.rent or 0) * len(l.charge_months) for l in ok_leases), Decimal("0"))),
        "deposit_charges_count": sum(1 for l in ok_leases if l.create_deposit_charge),
        "payments_total": len(plan.payments),
        "payments_new": len(new_payments),
        "payments_duplicate": sum(1 for p in plan.payments if p.duplicate and not p.errors),
        "rent_payments_total": _money_str(sum((p.amount for p in new_payments if p.payment_type == "rent"), Decimal("0"))),
        "deposit_payments_total": _money_str(sum((p.amount for p in new_payments if p.payment_type == "deposit"), Decimal("0"))),
    }
    has_work = (
        summary["leases_new_ended"] + summary["leases_new_active"]
        + summary["rent_charges_count"] + summary["payments_new"]
    ) > 0
    summary["can_commit"] = plan.error_count == 0 and has_work
    summary["nothing_to_import"] = plan.error_count == 0 and not has_work

    return {"summary": summary, "leases": lease_rows, "payments": payment_rows}


# ─── Commit ──────────────────────────────────────────────────────────────

def commit_import(
    db: Session,
    org_id: str,
    user_id: str,
    content: bytes,
    cutoff: date,
) -> dict:
    """Re-validate the file and write everything in the caller's transaction.
    Raises ImportBlocked if any row has an error. Sends no notifications."""
    plan = _analyze(db, org_id, content, cutoff)
    if plan.error_count:
        raise ImportBlocked(
            f"The file has {plan.error_count} row(s) with errors. Fix them and preview again — "
            "nothing was imported."
        )

    # 1. Tenants (one per new phone)
    tenant_id_by_phone: dict[str, str] = {}
    for phone, (name, email) in plan.new_tenant_keys.items():
        t = Tenant(
            id=str(uuid.uuid4()),
            organization_id=org_id,
            full_name=name,
            phone=phone,
            email=email,
        )
        db.add(t)
        tenant_id_by_phone[phone] = t.id
    db.flush()

    # 2. Leases, chronologically so ended leases land before current ones
    lease_id_by_ref: dict[str, str] = {}
    leases_touched: list[LeasePlan] = []
    created_leases = 0
    for lp in sorted(plan.leases, key=lambda l: l.start):
        tenant_id = lp.existing_tenant_id or tenant_id_by_phone[lp.phone]
        if lp.existing_lease_id:
            lease_id = lp.existing_lease_id
            if lp.backdate_existing:
                existing = db.query(Lease).filter(Lease.id == lease_id).first()
                if existing and lp.start < existing.start_date:
                    existing.start_date = lp.start
                    if not existing.move_in_date or existing.move_in_date > lp.start:
                        existing.move_in_date = lp.start
        else:
            lease = Lease(
                id=str(uuid.uuid4()),
                organization_id=org_id,
                unit_id=lp.unit_id,
                tenant_id=tenant_id,
                start_date=lp.start,
                end_date=lp.end,
                move_in_date=lp.start,
                rent_amount=lp.rent,
                deposit_amount=lp.deposit,
                billing_day=lp.billing_day,
                status=lp.status,
                custom_fields=[],
            )
            db.add(lease)
            db.flush()
            lease_id = lease.id
            created_leases += 1

            if lp.create_deposit_charge:
                db.add(Charge(
                    id=str(uuid.uuid4()),
                    organization_id=org_id,
                    lease_id=lease_id,
                    amount=lp.deposit,
                    amount_paid=Decimal("0.00"),
                    charge_type="deposit",
                    due_date=lp.start,
                    billing_month=_month_start(lp.start),
                    status="pending",
                ))

            # Normal lease creation opens a move-in inspection; only do that
            # for leases still running — an ended historical lease needs none.
            if lp.status == "active":
                create_inspection_for_lease(
                    db=db,
                    lease_id=lease_id,
                    organization_id=org_id,
                    inspection_type="move_in",
                    inspector_user_id=user_id,
                )

        lease_id_by_ref[lp.ref_key] = lease_id
        leases_touched.append(lp)

        # 3. Generated rent charges
        for (month, due) in lp.charge_months:
            db.add(Charge(
                id=str(uuid.uuid4()),
                organization_id=org_id,
                lease_id=lease_id,
                amount=lp.rent,
                amount_paid=Decimal("0.00"),
                charge_type="rent",
                due_date=due,
                billing_month=month,
                status="pending",
            ))
    db.flush()

    # 4. Payments (no receipts, no WhatsApp)
    created_payments = 0
    for pp in plan.payments:
        if pp.duplicate:
            continue
        lp = pp.lease
        tenant_id = lp.existing_tenant_id or tenant_id_by_phone[lp.phone]
        db.add(Payment(
            id=str(uuid.uuid4()),
            organization_id=org_id,
            tenant_id=tenant_id,
            lease_id=lease_id_by_ref[lp.ref_key],
            amount=pp.amount,
            payment_method=pp.method,
            payment_type=pp.payment_type,
            reference=pp.reference,
            payment_date=pp.payment_date,
        ))
        created_payments += 1
    db.flush()

    # 5. Settle each lease once (rent and deposit pools stay separate)
    touched_ids = list(dict.fromkeys(lease_id_by_ref.values()))
    for lid in touched_ids:
        recompute_lease_settlement(db, lid)
    db.flush()

    # 6. Reconciliation report straight from the database
    reconciliation = []
    totals = {k: Decimal("0") for k in (
        "rent_charged", "rent_paid", "deposit_required", "deposit_paid")}
    for lp in leases_touched:
        lid = lease_id_by_ref[lp.ref_key]
        rent_charged = _sum_charges(db, lid, "rent")
        deposit_required = _sum_charges(db, lid, "deposit")
        rent_paid = _sum_payments(db, lid, "rent")
        deposit_paid = _sum_payments(db, lid, "deposit")
        balance = rent_charged - rent_paid
        reconciliation.append({
            "lease_ref": lp.lease_ref,
            "lease_id": lid,
            "tenant_name": lp.existing_tenant_name or lp.tenant_name,
            "unit": lp.unit_label,
            "period": f"{lp.start} → {lp.end or 'ongoing'}",
            "lease_status": lp.status,
            "rent_charged": _money_str(rent_charged),
            "rent_paid": _money_str(rent_paid),
            "rent_arrears": _money_str(balance if balance > 0 else Decimal("0")),
            "rent_credit": _money_str(-balance if balance < 0 else Decimal("0")),
            "deposit_required": _money_str(deposit_required),
            "deposit_paid": _money_str(deposit_paid),
        })
        totals["rent_charged"] += rent_charged
        totals["rent_paid"] += rent_paid
        totals["deposit_required"] += deposit_required
        totals["deposit_paid"] += deposit_paid

    return {
        "cutoff_date": cutoff.isoformat(),
        "tenants_created": len(plan.new_tenant_keys),
        "leases_created": created_leases,
        "leases_existing_updated": sum(1 for l in leases_touched if l.existing_lease_id),
        "rent_charges_created": sum(len(l.charge_months) for l in leases_touched),
        "deposit_charges_created": sum(1 for l in leases_touched if l.create_deposit_charge),
        "payments_created": created_payments,
        "payments_skipped_duplicate": sum(1 for p in plan.payments if p.duplicate),
        "reconciliation": reconciliation,
        "totals": {k: _money_str(v) for k, v in totals.items()},
    }


def _sum_charges(db: Session, lease_id: str, ctype: str) -> Decimal:
    v = (
        db.query(func.coalesce(func.sum(Charge.amount), 0))
        .filter(Charge.lease_id == lease_id, Charge.charge_type == ctype)
        .scalar()
    )
    return Decimal(str(v or 0))


def _sum_payments(db: Session, lease_id: str, ptype: str) -> Decimal:
    v = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.lease_id == lease_id, Payment.payment_type == ptype)
        .scalar()
    )
    return Decimal(str(v or 0))


# ─── Template ────────────────────────────────────────────────────────────

def get_historical_template_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="DBEAFE")

    ins = wb.active
    ins.title = "Instructions"
    lines = [
        ("AlphaOne — historical data import", True),
        ("", False),
        ("Fill in the 'Leases' and 'Payments' sheets. Keep the sheet names and column headers exactly as they are.", False),
        ("Properties and units must already exist in AlphaOne — the names must match.", False),
        ("", False),
        ("LEASES sheet — one row per tenancy period (past and current)", True),
        ("lease_ref: any short code you choose, unique per row (e.g. L001). Payments use it to find the lease.", False),
        ("tenant_name, phone: required. A phone already in AlphaOne reuses that tenant — no duplicate people.", False),
        ("email: optional.", False),
        ("property_name, unit: must match AlphaOne exactly.", False),
        ("start_date: required. end_date: leave blank for the current tenant. Dates as YYYY-MM-DD or DD/MM/YYYY.", False),
        ("rent_amount: monthly rent for THAT tenancy. deposit_amount: optional, 0 if none.", False),
        ("billing_day: day of the month rent is due (1–31). Defaults to 1.", False),
        ("Rent charges are generated automatically for every month up to the cut-off — do not enter them.", False),
        ("Leases on the same unit must not overlap.", False),
        ("", False),
        ("PAYMENTS sheet — one row per payment received", True),
        ("lease_ref: must match a row on the Leases sheet.", False),
        ("payment_date, amount: required.", False),
        ("payment_type: REQUIRED — 'rent' or 'deposit'. It is never guessed.", False),
        ("payment_method: mpesa, cash or bank (defaults to mpesa).", False),
        ("reference: M-Pesa / bank reference. Strongly recommended — it stops the same payment being imported twice.", False),
        ("", False),
        ("Examples (do not paste these into the data sheets):", True),
        ("Leases: L001 | Jane Mwangi | 0712345678 | | Riverside Apartments | A1 | 2024-01-01 | 2024-12-31 | 12000 | 12000 | 1", False),
        ("Payments: L001 | 2024-01-01 | 12000 | deposit | mpesa | RAB12CD34E", False),
        ("Payments: L001 | 2024-01-03 | 12000 | rent | mpesa | RAC45FG67H", False),
        ("", False),
        ("Nothing is saved until you Preview, fix all errors, and confirm the import. No tenant messages are sent.", False),
    ]
    for i, (text, is_bold) in enumerate(lines, start=1):
        c = ins.cell(row=i, column=1, value=text)
        if is_bold:
            c.font = bold
    ins.column_dimensions["A"].width = 120

    for title, headers, text_cols in (
        ("Leases", LEASE_HEADERS, {"phone", "lease_ref"}),
        ("Payments", PAYMENT_HEADERS, {"reference", "lease_ref"}),
    ):
        ws = wb.create_sheet(title)
        ws.append(headers)
        for idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=idx)
            cell.font = bold
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal="center")
            col = openpyxl.utils.get_column_letter(idx)
            ws.column_dimensions[col].width = max(14, len(h) + 4)
            if h in text_cols:
                # Text format so phones keep their leading zero.
                for r in range(2, 2001):
                    ws.cell(row=r, column=idx).number_format = "@"
        ws.freeze_panes = "A2"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
