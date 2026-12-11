# backend/app/services/billing_service.py
"""
Charge settlement (Sprint 4.5 partial-payment fix; Sprint 6.2 deposit split;
Bundle 2 tenancy chains).

Single source of truth for how payments settle against charges. Payments are
recorded as lump sums against a lease (not allocated to a specific charge), so
we derive each charge's settled amount by allocating the payments across the
charges oldest-first (by due date).

Sprint 6.2 (#7) — deposits are separated from rent:
  - Payments are typed: payment_type in ("rent", "deposit").
  - Charges are typed:  charge_type  in ("rent", "deposit").
  - Rent payments settle ONLY rent charges (oldest-first).
  - Deposit payments settle ONLY the deposit charge(s).
  A rent payment can never absorb the deposit charge, and vice versa — the two
  money pools are allocated independently. This keeps dashboards honest:
  rent-collection figures never include deposit money.

Bundle 2 — tenancy chains (transfer between units):
  When a tenant is transferred from one unit to another, the new lease points
  back at the old one (Lease.transferred_from_lease_id). The linked leases are
  ONE tenancy, so settlement pools every charge and payment across the whole
  chain. Nothing is moved or invented:
    - each charge and payment stays on the lease (and unit) where it happened,
      so both units keep accurate history;
    - credit on the old lease settles the new lease's rent, and a payment on
      the new lease settles any arrears left on the old one;
    - the single deposit charge (on the first lease) is settled by deposit
      payments made on any lease in the chain.
  A lease that was never transferred is a chain of one, so its behaviour is
  exactly as before.

Call recompute_lease_settlement whenever a lease's money picture changes:
  - a payment is recorded or edited     (payments.py, payment_batch.py)
  - monthly charges are generated       (charges.py)
  - a charge is created or edited       (leases.py, charges.py)
  - a tenant is transferred             (lease_transfer_service.py)
It can be called with ANY lease in the chain.

Status rule (unchanged):
  paid     -> fully covered          (amount_paid >= amount)
  partial  -> some covered, balance remaining (0 < amount_paid < amount)
  overdue  -> nothing covered AND past the due date
  pending  -> nothing covered, not yet due
"""
from datetime import date
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.charge import Charge
from app.models.lease import Lease
from app.models.payment import Payment


# ─── Tenancy chain helpers (Bundle 2) ─────────────────────────────────────

def tenancy_lease_ids(db: Session, lease_id: str) -> list:
    """Every lease id in the tenancy chain that contains lease_id, oldest
    first. A lease that was never transferred returns [lease_id].

    Walks back through transferred_from_lease_id to the first lease, then
    forward through the leases that point at it. A lease can only be
    transferred while active, so each lease has at most one successor.
    The `seen` sets guard against a corrupt loop in the data."""
    row = (
        db.query(Lease.id, Lease.transferred_from_lease_id)
        .filter(Lease.id == lease_id)
        .first()
    )
    if not row:
        return [lease_id]

    # Walk back to the first lease of the tenancy.
    root = row
    seen = {row.id}
    while root.transferred_from_lease_id and root.transferred_from_lease_id not in seen:
        prev = (
            db.query(Lease.id, Lease.transferred_from_lease_id)
            .filter(Lease.id == root.transferred_from_lease_id)
            .first()
        )
        if not prev:
            break
        seen.add(prev.id)
        root = prev

    # Walk forward from the first lease.
    chain = [root.id]
    visited = {root.id}
    current = root.id
    while True:
        nxt = (
            db.query(Lease.id)
            .filter(Lease.transferred_from_lease_id == current)
            .first()
        )
        if not nxt or nxt.id in visited:
            break
        chain.append(nxt.id)
        visited.add(nxt.id)
        current = nxt.id
    return chain


def current_lease_id(db: Session, lease_id: str) -> str:
    """The latest lease in the tenancy chain. Used to redirect money that
    arrives against an old (transferred) lease onto the lease that is live
    now — e.g. a WhatsApp payment-evidence item created before the transfer."""
    return tenancy_lease_ids(db, lease_id)[-1]


def deposit_remaining(db: Session, lease_id: str) -> float:
    """Unpaid deposit for the tenancy that contains lease_id (summed across
    every deposit charge in the chain). 0.0 when fully paid or no deposit
    charge exists. Reads committed/flushed values, so flush pending payments
    first if they should count."""
    ids = tenancy_lease_ids(db, lease_id)
    remaining = float(
        db.query(func.coalesce(func.sum(Charge.amount - Charge.amount_paid), 0))
        .filter(Charge.lease_id.in_(ids), Charge.charge_type == "deposit")
        .scalar()
        or 0
    )
    return remaining if remaining > 0.01 else 0.0


def tenancy_rent_balance(db: Session, lease_id: str) -> float:
    """Rent charged minus rent paid across the whole tenancy chain.
    Positive = arrears, negative = credit. Deposit money is excluded."""
    ids = tenancy_lease_ids(db, lease_id)
    charged = float(
        db.query(func.coalesce(func.sum(Charge.amount), 0))
        .filter(Charge.lease_id.in_(ids), Charge.charge_type == "rent")
        .scalar()
        or 0
    )
    paid = float(
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.lease_id.in_(ids), Payment.payment_type == "rent")
        .scalar()
        or 0
    )
    return round(charged - paid, 2)


# ─── Settlement ───────────────────────────────────────────────────────────

def _allocate(charges, total_paid, today):
    """Allocate a pool of money across a set of charges oldest-first,
    setting amount_paid + status on each. Mutates the charge objects."""
    remaining = total_paid
    for charge in charges:
        amt = float(charge.amount)
        applied = min(remaining, amt) if remaining > 0 else 0.0
        charge.amount_paid = applied
        remaining -= applied

        if applied >= amt:
            charge.status = "paid"
        elif applied > 0:
            charge.status = "partial"
        elif charge.due_date < today:
            charge.status = "overdue"
        else:
            charge.status = "pending"


def recompute_lease_settlement(db: Session, lease_id: str) -> None:
    """Re-settle every charge in the tenancy chain that contains lease_id."""
    today = date.today()
    lease_ids = tenancy_lease_ids(db, lease_id)

    # ── Rent pool ──────────────────────────────────────────────────────
    rent_paid = float(
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.lease_id.in_(lease_ids), Payment.payment_type == "rent")
        .scalar()
    )
    rent_charges = (
        db.query(Charge)
        .filter(Charge.lease_id.in_(lease_ids), Charge.charge_type == "rent")
        .order_by(Charge.due_date.asc())  # oldest first
        .all()
    )
    _allocate(rent_charges, rent_paid, today)

    # ── Deposit pool ───────────────────────────────────────────────────
    deposit_paid = float(
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.lease_id.in_(lease_ids), Payment.payment_type == "deposit")
        .scalar()
    )
    deposit_charges = (
        db.query(Charge)
        .filter(Charge.lease_id.in_(lease_ids), Charge.charge_type == "deposit")
        .order_by(Charge.due_date.asc())
        .all()
    )
    _allocate(deposit_charges, deposit_paid, today)
