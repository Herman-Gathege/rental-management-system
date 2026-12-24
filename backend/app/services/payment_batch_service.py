# backend/app/services/payment_batch_service.py
"""
CSV batch payment ingestion — parsing + matching (Sprint 4.5 spinoff).

This module is the read-only half: parse a bank / M-Pesa statement CSV and
match each row to a tenant + active lease, producing a review report. It writes
NOTHING to the database — committing matched rows into payments is a separate
step (payment_batch service.commit_batch / the /commit route) so the user can
review and fix flagged rows before any money is recorded.

Expected statement format (headers: Date, Transaction, Currency, Deposit):
    29/04/2026,"MPESA TO ACC 0100316372900 UDTQS2OHFR TIMESTAMP: 254724735509 TO 0100316372900","KES","26,000.00"

Matching strategy (Sprint 7.1 — review-item-first):
  1. Reference lookup: the M-Pesa reference from the statement is matched
     against payment_review_items (created from WhatsApp payment evidence).
     If a review item with a tenant_id is found, the tenant, phone, and lease
     are taken from that record.
  2. Phone fallback: if no review-item match is found, the payer phone
     (after "TIMESTAMP:") identifies the tenant -> tenant.phone,
     compared on the last 9 local digits so 0724…/254724…/+254724… all match.

The M-Pesa code (the token after the ACC number) is the transaction
reference, stored on the payment and used for duplicate detection.

Sprint 6.2 (#7) — deposit awareness in preview:
  When a matched row lands on a lease with an outstanding deposit charge, we
  compare row.amount against the remaining deposit balance. If the row can't
  cover the deposit in full, it's flagged as `insufficient_first_payment`
  instead of `matched`. Rule from spec:
    - New tenant, first payment MUST cover at least the full deposit.
    - Partial deposits are not allowed.
  Commit-time also enforces this — preview is a heads-up so the landlord
  doesn't waste a click on Record. Split (deposit + rent) happens at commit.

Dec 2026 — bank narration formats + transaction-code-first matching:
  The bank keeps changing how it writes the Transaction column. Every format
  carries a transaction code, and tenants forward their M-Pesa message on
  WhatsApp, so the CODE is the primary key for matching. Recognised formats:
    A. MPESA TO ACC <acct> <CODE> TIMESTAMP: <phone> TO <acct>
    B. MPESA SENDER <NAME> <CODE> FROM <paybill> TO <acct>
    C. Transaction Reference: <CODE>; MOBILE NO: <phone>
    D. <CODE> 2547****032 - <NAME> **              (masked phone)
    E. PESA|<bank ref> <PAYER NAME>|<branch>       (PesaLink transfer)
  Anything else: the line is searched for an M-Pesa-shaped code (10 letters
  and digits, at least one of each) and a full Kenyan phone, so a new bank
  layout still yields a code instead of nothing.

  Matching order per row:
    1. Code -> WhatsApp / review evidence (reference OR the code the WhatsApp
       parser extracted), whether or not it is already linked to a tenant;
       evidence without a tenant still gives the sender's phone.
    2. Full phone from the statement line (formats A and C).
    3. Otherwise "unmatched" — sent to Payment Review with the code, payer
       name and any partial phone filled in. Names and masked phones are
       only HINTS (suggested tenants); they never apply a payment.
  Codes are compared in upper case. The statement may be .csv or .xlsx, and
  columns are found by their header (Date / Transaction / Deposit) when a
  header row is present.
"""
import csv
import io
import re
from datetime import date, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.lease import Lease
from app.models.payment import Payment
from app.models.charge import Charge
from app.models.payment_review_item import PaymentReviewItem
from app.core.encryption import blind_index, decrypt_value
from app.services.billing_service import deposit_remaining, current_lease_id

# ─── Bank narration formats (see module docstring) ───────────────────────
# A. "MPESA TO ACC 0100316372900 UDTQS2OHFR TIMESTAMP: 254724735509 TO 0100316372900"
_FMT_ACC = re.compile(r"ACC\s+\d+\s+([A-Z0-9-]+)\s+TIMESTAMP:\s*(\d+)", re.IGNORECASE)
# B. "MPESA SENDER ZEPHE RADUMA ODHIAMBO UK1P60EVU1 FROM 329329 TO 0100316372900"
_FMT_SENDER = re.compile(r"SENDER\s+(.+?)\s+([A-Z0-9]{8,12})\s+FROM\b", re.IGNORECASE)
# C. "Transaction Reference: TKQAVB789U; MOBILE NO: 254716324944"
_FMT_TXREF = re.compile(
    r"Transaction\s+Reference:\s*([A-Z0-9]+)\s*;?\s*(?:MOBILE\s+NO:\s*(\d+))?",
    re.IGNORECASE,
)
# D. "UAVO15EI8G 25479****032 - TIMOTHY **"
_FMT_MASKED = re.compile(r"^\s*([A-Z0-9]{8,12})\s+(\d{3,6}\*+\d{2,4})\s*-\s*(.*)$", re.IGNORECASE)
# E. "PESA|00570002202611110954442VSJZH02 KINGPIN SOLUTIONS|0057"
_FMT_PESALINK = re.compile(r"^\s*PESA\|([A-Z0-9]+)\s+(.+?)\|", re.IGNORECASE)

# Fallbacks for layouts we haven't seen yet.
_ANY_MPESA_CODE = re.compile(r"\b(?=[A-Z0-9]{10}\b)(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z][A-Z0-9]*[A-Z])[A-Z][A-Z0-9]{9}\b")
_ANY_PHONE = re.compile(r"(?<!\d)(?:254|0)(?:7|1)\d{8}(?!\d)")


def _clean_name(raw):
    name = re.sub(r"[*]+", " ", raw or "")
    name = re.sub(r"\s+", " ", name).strip(" -|")
    return name or None


def parse_narration(txn: str) -> dict:
    """Pull the transaction code, payer phone, payer name and (for masked
    numbers) the visible phone digits out of one bank narration.

    Returns {"reference", "phone", "payer_name", "masked_phone", "format"}.
    The code is always upper case. Unknown layouts fall back to searching the
    text for an M-Pesa-shaped code and a full phone number."""
    txn = (txn or "").strip()
    out = {"reference": None, "phone": None, "payer_name": None,
           "masked_phone": None, "format": None}
    if not txn:
        return out

    m = _FMT_ACC.search(txn)
    if m:
        out.update(reference=m.group(1), phone=m.group(2), format="acc_timestamp")
    else:
        m = _FMT_SENDER.search(txn)
        if m:
            out.update(payer_name=_clean_name(m.group(1)), reference=m.group(2), format="mpesa_sender")
        else:
            m = _FMT_TXREF.search(txn)
            if m:
                out.update(reference=m.group(1), phone=m.group(2), format="transaction_reference")
            else:
                m = _FMT_MASKED.search(txn)
                if m:
                    out.update(reference=m.group(1), masked_phone=m.group(2),
                               payer_name=_clean_name(m.group(3)), format="masked_phone")
                else:
                    m = _FMT_PESALINK.search(txn)
                    if m:
                        out.update(reference=m.group(1), payer_name=_clean_name(m.group(2)),
                                   format="pesalink")

    if not out["reference"]:
        m = _ANY_MPESA_CODE.search(txn.upper())
        if m:
            out.update(reference=m.group(0), format=out["format"] or "unknown_layout")
    if not out["phone"]:
        m = _ANY_PHONE.search(txn)
        if m:
            out["phone"] = m.group(0)

    if out["reference"]:
        out["reference"] = out["reference"].upper()
    return out


def _norm_phone(raw):
    """Reduce any phone format to its last 9 local digits for matching.
    254724735509 / 0724735509 / +254 724 735509 -> 724735509"""
    if not raw:
        return None
    digits = re.sub(r"\D", "", str(raw))
    if not digits:
        return None
    return digits[-9:] if len(digits) >= 9 else digits


def _parse_amount(raw):
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    cleaned = str(raw).replace(",", "").strip().strip('"')
    cleaned = re.sub(r"(?i)kes|ksh", "", cleaned).strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_date(raw):
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    raw = (str(raw) if raw is not None else "").strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _read_rows(content: bytes) -> list:
    """Rows from a .csv or .xlsx statement (xlsx files start with 'PK')."""
    if content[:2] == b"PK":
        try:
            import openpyxl
        except ImportError:  # pragma: no cover
            raise ValueError("Excel statements need openpyxl installed; upload a .csv instead")
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
        ws = wb.active
        return [list(r) for r in ws.iter_rows(values_only=True)]
    text = content.decode("utf-8-sig", errors="replace")
    return [r for r in csv.reader(io.StringIO(text))]


_DATE_HEADERS = {"date", "transaction date", "value date", "posting date"}
_TXN_HEADERS = {"transaction", "description", "narration", "details", "particulars", "transaction details"}
_AMOUNT_HEADERS = {"deposit", "credit", "amount", "money in", "paid in", "credit amount"}


def parse_statement(content: bytes) -> list:
    """Parse a bank statement (.csv or .xlsx) into raw row dicts. Tolerant of
    a header row and blank lines. Columns are found by header name when a
    header is present; otherwise Date, Transaction, Currency, Deposit order."""
    rows = _read_rows(content)
    if not rows:
        return []

    date_i, txn_i, amt_i = 0, 1, 3
    start = 0
    header = [str(c or "").strip().lower() for c in rows[0]]
    if any(h in _DATE_HEADERS for h in header) and (
        any(h in _TXN_HEADERS for h in header) or any(h in _AMOUNT_HEADERS for h in header)
    ):
        start = 1
        # D15D (additive): upfront header validation — required columns present?
        has_date = any(h in _DATE_HEADERS for h in header)
        has_amount = any(h in _AMOUNT_HEADERS for h in header)
        missing = []
        if not has_date:
            missing.append("Date")
        if not has_amount:
            missing.append("Amount")
        if missing:
            raise ValueError(
                "Your file is missing required columns: "
                + ", ".join(missing)
                + ". Required: Date, Amount. Optional: Reference, Description, Tenant Phone."
            )
        for i, h in enumerate(header):
            if h in _DATE_HEADERS:
                date_i = i
            elif h in _TXN_HEADERS:
                txn_i = i
            elif h in _AMOUNT_HEADERS:
                amt_i = i

    parsed = []
    line_no = start
    for row in rows[start:]:
        line_no += 1
        if not row or all(c is None or not str(c).strip() for c in row):
            continue

        date_raw = row[date_i] if len(row) > date_i else ""
        txn = row[txn_i] if len(row) > txn_i else ""
        amount_raw = row[amt_i] if len(row) > amt_i else (row[-1] if row else "")
        txn = str(txn or "").strip()

        info = parse_narration(txn)
        parsed.append({
            "row": line_no,
            "date": _parse_date(date_raw),
            "amount": _parse_amount(amount_raw),
            "reference": info["reference"],
            "phone": info["phone"],
            "payer_name": info["payer_name"],
            "masked_phone": info["masked_phone"],
            "format": info["format"],
            "raw": txn,
        })
    return parsed


def _name_tokens(name):
    return {t for t in re.split(r"[^a-z]+", (name or "").lower()) if len(t) >= 3}


def _suggest_tenants(tenants_plain: list, payer_name, masked_phone) -> list:
    """Hints for Payment Review — never used to apply a payment.
    tenants_plain: [(tenant, plain_phone_or_None)]."""
    hints = []
    tokens = _name_tokens(payer_name)
    vis = None
    if masked_phone:
        parts = re.split(r"\*+", masked_phone)
        if len(parts) == 2:
            vis = (re.sub(r"\D", "", parts[0]), re.sub(r"\D", "", parts[1]))
    for t, plain in tenants_plain:
        reasons = []
        if tokens:
            common = tokens & _name_tokens(t.full_name)
            if len(common) >= 2 or (len(tokens) == 1 and common):
                reasons.append("name")
        if vis and plain:
            d = re.sub(r"\D", "", plain)
            if d.startswith("0"):
                d = "254" + d[1:]
            if d.startswith(vis[0]) and d.endswith(vis[1]):
                reasons.append("phone digits")
        if reasons:
            hints.append({"tenant_id": t.id, "tenant_name": t.full_name, "matched_on": reasons})
    # Strongest first: both signals, then phone, then name.
    hints.sort(key=lambda h: (-len(h["matched_on"]), "phone digits" not in h["matched_on"]))
    return hints[:5]


def _deposit_outstanding_by_lease(db: Session, org_id: str) -> dict:
    """Return {lease_id: remaining_deposit_balance} for every lease in the org
    whose deposit charge(s) aren't fully paid. Sums across deposit charges in
    case a lease somehow has multiple (data drift). Excludes leases whose
    deposit is fully paid so the caller can do a simple `if lease_id in dict`.
    """
    balances = {}
    rows = (
        db.query(
            Charge.lease_id,
            func.coalesce(func.sum(Charge.amount - Charge.amount_paid), 0).label("remaining"),
        )
        .filter(
            Charge.organization_id == org_id,
            Charge.charge_type == "deposit",
        )
        .group_by(Charge.lease_id)
        .all()
    )
    for lease_id, remaining in rows:
        remaining = float(remaining or 0)
        # Small tolerance for float noise around 0.
        if remaining > 0.01:
            balances[lease_id] = remaining
    return balances


def build_preview(db: Session, org_id: str, parsed: list) -> dict:
    """Match parsed rows to tenants (review-item-first) + active leases. No DB writes.

    Per-row status:
      matched                       -> tenant + single active lease, amount OK
      insufficient_first_payment    -> matched lease has outstanding deposit and
                                       row.amount < deposit balance
      multiple_leases               -> tenant found, >1 active lease (needs pick)
      no_active_lease               -> tenant found, no active lease
      unmatched                     -> no tenant found
      duplicate                     -> M-Pesa reference already recorded
      parse_error                   -> couldn't read amount from the row

    Matching strategy:
      1. Reference lookup: match the M-Pesa reference against payment_review_items
         in the same org. If a review item with tenant_id is found, the tenant,
         phone, and lease are taken from that record.
      2. Phone fallback: if no review-item match, fall back to the existing
         phone-based tenant lookup.
    """
    tenants = db.query(Tenant).filter(Tenant.organization_id == org_id).all()
    by_hash = {}
    tenants_plain = []   # (tenant, plain phone) for review hints
    for t in tenants:
        for raw in (t.phone, t.alternative_phone):
            if not raw:
                continue
            plain = decrypt_value(raw)
            if not plain:
                continue
            tenants_plain.append((t, plain))
            h = blind_index(plain)
            if h:
                by_hash[h] = t
            digits = re.sub(r"[^\d]", "", plain)
            if digits:
                h2 = blind_index(digits)
                if h2:
                    by_hash[h2] = t

    # Dec 2026: evidence is keyed by BOTH its reference and the code the
    # WhatsApp parser extracted, in upper case, and includes items not yet
    # linked to a tenant (their sender phone can still identify the tenant).
    # Items linked to a tenant win when two share a code.
    review_items_by_ref = {}
    for ri in (
        db.query(PaymentReviewItem)
        .filter(PaymentReviewItem.organization_id == org_id)
        .all()
    ):
        for code in (ri.reference, getattr(ri, "extracted_reference", None)):
            key = (code or "").strip().upper()
            if not key:
                continue
            current = review_items_by_ref.get(key)
            if current is None or (not current.tenant_id and ri.tenant_id):
                review_items_by_ref[key] = ri

    # Bundle 2: deposit outstanding is worked out per tenancy chain (the
    # deposit charge may sit on an earlier lease after a transfer), so it's
    # looked up per lease rather than from a per-lease map.
    def _deposit_due(lid):
        remaining = deposit_remaining(db, lid)
        return remaining if remaining > 0 else None

    results = []
    for p in parsed:
        item = {
            "row": p["row"],
            "date": p["date"].isoformat() if p["date"] else None,
            "amount": p["amount"],
            "reference": p["reference"],
            "phone": p["phone"],
            "payer_name": p.get("payer_name"),
            "masked_phone": p.get("masked_phone"),
            "format": p.get("format"),
            "suggested_tenants": [],
            "raw": p["raw"],
            "status": None,
            "tenant_id": None,
            "tenant_name": None,
            "lease_id": None,
            "lease_options": [],
            "whatsapp_matches": [],
            "deposit_outstanding": None,  # populated for insufficient_first_payment
        }

        if not p["amount"]:
            item["status"] = "parse_error"
            results.append(item)
            continue

        tenant = None
        phone = p["phone"]

        # ─── Step 1: reference -> payment_review_items ───
        review_item = None
        if p["reference"]:
            review_item = review_items_by_ref.get(p["reference"])
            if review_item:
                phone = review_item.payer_phone or phone
                if review_item.tenant_id:
                    tenant = next(
                        (t for t in tenants if t.id == review_item.tenant_id),
                        None,
                    )
                    item["whatsapp_matches"].append({
                        "review_item_id": review_item.id,
                        "source": review_item.source,
                        "message_timestamp": review_item.message_timestamp.isoformat() if review_item.message_timestamp else None,
                        "payer_name": review_item.payer_name,
                    })

        # ─── Step 2: phone fallback if no review-item match ───
        if not tenant and phone:
            phone_hash = blind_index(phone)
            tenant = by_hash.get(phone_hash)
            if not tenant:
                digits_only = re.sub(r"[^\d]", "", phone or "")
                if digits_only:
                    tenant = by_hash.get(blind_index(digits_only))

        if tenant:
            item["tenant_id"] = tenant.id
            item["tenant_name"] = tenant.full_name
            item["phone"] = phone or item["phone"]

        # Duplicate reference check — takes precedence over unmatched /
        # multi-lease / etc. since a payment already exists.
        if p["reference"]:
            already = (
                db.query(Payment.id)
                .filter(
                    Payment.organization_id == org_id,
                    func.upper(Payment.reference) == p["reference"].upper(),
                )
                .first()
            )
            if already:
                item["status"] = "duplicate"
                results.append(item)
                continue

        # No tenant matched → unmatched; give Payment Review some hints.
        if not tenant:
            item["status"] = "unmatched"
            item["suggested_tenants"] = _suggest_tenants(
                tenants_plain, p.get("payer_name"), p.get("masked_phone")
            )
            results.append(item)
            continue

        # Determine lease: prefer review-item lease, then active leases for tenant.
        lease_id = None
        if review_item and review_item.lease_id:
            # Bundle 2: evidence logged before a transfer points at the old
            # lease — book it on the tenancy's current lease instead.
            lease_id = current_lease_id(db, review_item.lease_id)
        else:
            active_leases = (
                db.query(Lease)
                .filter(
                    Lease.tenant_id == tenant.id,
                    Lease.organization_id == org_id,
                    Lease.status == "active",
                )
                .all()
            )
            if len(active_leases) == 1:
                lease_id = active_leases[0].id
            elif len(active_leases) > 1:
                item["status"] = "multiple_leases"
                item["lease_options"] = [
                    {
                        "lease_id": l.id,
                        "unit_id": l.unit_id,
                        "rent_amount": float(l.rent_amount) if l.rent_amount is not None else None,
                        # Include deposit-outstanding per option so the frontend
                        # can render an inline warning against the specific
                        # lease the landlord picks.
                        "deposit_outstanding": _deposit_due(l.id),
                    }
                    for l in active_leases
                ]
                results.append(item)
                continue

        if lease_id:
            # ─── Sprint 6.2 (#7): first-payment-must-cover-deposit check ───
            # If this lease still owes on its deposit and the row can't cover
            # the balance, flag it. Commit-time enforces this too — preview
            # is a heads-up.
            deposit_due = _deposit_due(lease_id)
            if deposit_due and float(p["amount"]) < deposit_due:
                item["status"] = "insufficient_first_payment"
                item["lease_id"] = lease_id
                item["deposit_outstanding"] = deposit_due
                results.append(item)
                continue

            item["status"] = "matched"
            item["lease_id"] = lease_id
            # Attach deposit_outstanding on matched rows too so the frontend
            # can hint "Will be split: KES X to deposit, KES Y to rent" in the
            # preview row. Optional to display.
            if deposit_due:
                item["deposit_outstanding"] = deposit_due
        else:
            item["status"] = "no_active_lease"

        results.append(item)

    summary = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1

    return {
        "total_rows": len(results),
        "summary": summary,
        "rows": results,
    }


# ─── Sprint 7 cleanup: downloadable template ─────────────────────────────

def get_batch_payment_template_csv() -> str:
    """Return the M-Pesa statement CSV template as a string.

    Mirrors the exact format the parser expects — Date, Transaction, Currency,
    Deposit columns; Transaction contains the ACC/reference/TIMESTAMP payload
    with the payer phone. The sample rows are illustrative so a user opening
    the file in Excel sees what a real row looks like; delete them before
    uploading a real statement.
    """
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Date", "Transaction", "Currency", "Deposit"])
    writer.writerow([
        "29/04/2026",
        "MPESA TO ACC 0100316372900 UDTQS2OHFR TIMESTAMP: 254724735509 TO 0100316372900",
        "KES",
        "26,000.00",
    ])
    writer.writerow([
        "30/04/2026",
        "MPESA TO ACC 0100316372900 UDTQS2OHG1 TIMESTAMP: 254711223344 TO 0100316372900",
        "KES",
        "15,500.00",
    ])
    writer.writerow([
        "01/05/2026",
        "MPESA TO ACC 0100316372900 UDTQS2OHG5 TIMESTAMP: 254799887766 TO 0100316372900",
        "KES",
        "32,000.00",
    ])
    # Other bank layouts the parser also reads (Dec 2026).
    writer.writerow([
        "02/05/2026",
        "MPESA SENDER JANE WANJIKU MWANGI UK1P60EVU1 FROM 329329 TO 0100316372900",
        "KES",
        "12,000.00",
    ])
    writer.writerow([
        "03/05/2026",
        "Transaction Reference: TKQAVB789U; MOBILE NO: 254716324944",
        "KES",
        "12,000.00",
    ])
    return out.getvalue()
