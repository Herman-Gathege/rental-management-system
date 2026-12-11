#backend\app\services\deposit_service.py
#
# Bundle 3 (Dec 2026) — optional per-type deposits on a lease.
#
# The base deposit (Lease.deposit_amount) works exactly as before. On top of
# it a property can offer four optional deposits: water, garbage, electricity
# and service charge. Each filled one gets its own deposit charge
# (charge_type "deposit", deposit_kind "water" / "garbage" / ...), so all the
# existing deposit logic — deposit-first payments, the Bundle 2 transfer
# chain, move-out reconciliation — covers them with no extra code.
#
# Rules (locked with Anne, 11 Dec 2026):
#   - Switched on per property. A value for a switched-off deposit is refused
#     on new leases.
#   - Water = rate x basis, both > 0. The rate and basis are kept on the lease.
#   - Other optional amounts: blank, or above zero. Negatives are refused.
#   - Base deposit is required on create; 0 is allowed and creates no charge.
#   - Edit: an optional deposit can be raised, or lowered down to what has
#     been paid on it. Clearing it removes its charge only if nothing has
#     been paid on it.
#
# Nothing here commits. Callers commit once, so every change is all-or-nothing.
import uuid
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from app.models.charge import Charge
from app.models.lease import Lease
from app.models.property import Property
from app.services.billing_service import tenancy_lease_ids


class DepositError(Exception):
    """A deposit value the user must fix. Always a 400."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


# kind -> (lease column, property switch, label)
OPTIONAL_DEPOSITS = {
    "water": ("water_deposit", "offers_water_deposit", "Water deposit"),
    "garbage": ("garbage_deposit", "offers_garbage_deposit", "Garbage deposit"),
    "electricity": ("electricity_deposit", "offers_electricity_deposit", "Electricity deposit"),
    "service_charge": ("service_charge_deposit", "offers_service_charge_deposit", "Service charge deposit"),
}

DEPOSIT_LABELS = {"base": "Base deposit", **{k: v[2] for k, v in OPTIONAL_DEPOSITS.items()}}

# Lease fields the API accepts for optional deposits. "water_deposit" itself is
# never taken from the client: it is always rate x basis.
OPTIONAL_INPUT_FIELDS = (
    "water_deposit_rate",
    "water_deposit_basis",
    "garbage_deposit",
    "electricity_deposit",
    "service_charge_deposit",
)

CENT = Decimal("0.01")


def deposit_label(kind) -> str:
    return DEPOSIT_LABELS.get(kind or "base", "Deposit")


def property_deposit_settings(prop: Property) -> dict:
    return {
        "offers_water_deposit": bool(getattr(prop, "offers_water_deposit", False)),
        "offers_garbage_deposit": bool(getattr(prop, "offers_garbage_deposit", False)),
        "offers_electricity_deposit": bool(getattr(prop, "offers_electricity_deposit", False)),
        "offers_service_charge_deposit": bool(getattr(prop, "offers_service_charge_deposit", False)),
    }


def lease_deposit_fields(lease: Lease) -> dict:
    def f(v):
        return float(v) if v is not None else None

    return {
        "water_deposit": f(lease.water_deposit),
        "water_deposit_rate": f(lease.water_deposit_rate),
        "water_deposit_basis": f(lease.water_deposit_basis),
        "garbage_deposit": f(lease.garbage_deposit),
        "electricity_deposit": f(lease.electricity_deposit),
        "service_charge_deposit": f(lease.service_charge_deposit),
    }


def _money(value, label: str):
    """None/blank -> None. Otherwise a Decimal; text or negatives are refused."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise DepositError(f"{label} must be a number.")
    if d < 0:
        raise DepositError(f"{label} can't be negative.")
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


def validate_base_deposit(value) -> Decimal:
    """Base deposit on create: must be given; 0 is allowed."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise DepositError(
            "Base deposit is required. Enter 0 if this tenant pays no base deposit."
        )
    return _money(value, "Base deposit")


def resolve_optional_deposits(values: dict) -> dict:
    """
    Turn the submitted fields into {kind: Decimal | None}, plus the water
    rate and basis. Only kinds whose fields were submitted appear in the
    result, so an edit that doesn't mention garbage leaves garbage alone.

    0 counts as blank (not charged).
    """
    out = {}

    if "water_deposit_rate" in values or "water_deposit_basis" in values:
        rate = _money(values.get("water_deposit_rate"), "Water rate")
        basis = _money(values.get("water_deposit_basis"), "Water basis")
        rate = rate if rate and rate > 0 else None
        basis = basis if basis and basis > 0 else None
        if rate is None and basis is None:
            out["water"] = None
            out["_water_rate"] = None
            out["_water_basis"] = None
        elif rate is None or basis is None:
            raise DepositError(
                "Water deposit needs both a rate and a basis above zero, or leave both blank."
            )
        else:
            out["water"] = (rate * basis).quantize(CENT, rounding=ROUND_HALF_UP)
            out["_water_rate"] = rate
            out["_water_basis"] = basis

    for kind in ("garbage", "electricity", "service_charge"):
        field, _, label = OPTIONAL_DEPOSITS[kind]
        if field in values:
            amt = _money(values.get(field), label)
            out[kind] = amt if amt and amt > 0 else None

    return out


def _check_switched_on(prop: Property, resolved: dict, lease: Lease = None):
    """
    A value for a deposit the property doesn't offer is refused. On edit, a
    lease that already carries that deposit may still change or clear it
    (the switch may have been turned off after the lease was created).
    """
    for kind, amount in resolved.items():
        if kind.startswith("_") or amount is None:
            continue
        field, switch, label = OPTIONAL_DEPOSITS[kind]
        if getattr(prop, switch, False):
            continue
        if lease is not None and getattr(lease, field) is not None:
            continue
        raise DepositError(f"{label} isn't switched on for {prop.name}.")


def _apply_to_lease(lease: Lease, resolved: dict):
    for kind, amount in resolved.items():
        if kind.startswith("_"):
            continue
        setattr(lease, OPTIONAL_DEPOSITS[kind][0], amount)
    if "water" in resolved:
        lease.water_deposit_rate = resolved.get("_water_rate")
        lease.water_deposit_basis = resolved.get("_water_basis")


def _new_deposit_charge(org_id: str, lease_id: str, amount: Decimal, kind: str) -> Charge:
    today = date.today()
    return Charge(
        id=str(uuid.uuid4()),
        organization_id=org_id,
        lease_id=lease_id,
        amount=amount,
        amount_paid=0,
        charge_type="deposit",
        deposit_kind=kind,
        due_date=today,
        billing_month=today,
        status="pending",
    )


def create_lease_deposit_charges(db, *, lease: Lease, prop: Property, org_id: str,
                                 base_amount: Decimal, optional_values: dict) -> dict:
    """
    On lease creation: one base deposit charge if base > 0, plus one charge
    per filled optional deposit. Returns {kind: amount} of what was created,
    for the activity log.
    """
    resolved = resolve_optional_deposits(optional_values)
    _check_switched_on(prop, resolved)
    _apply_to_lease(lease, resolved)

    created = {}
    if base_amount and base_amount > 0:
        db.add(_new_deposit_charge(org_id, lease.id, base_amount, "base"))
        created["base"] = float(base_amount)

    for kind, amount in resolved.items():
        if kind.startswith("_") or amount is None:
            continue
        db.add(_new_deposit_charge(org_id, lease.id, amount, kind))
        created[kind] = float(amount)

    if "water" in created:
        created["water_rate"] = float(lease.water_deposit_rate)
        created["water_basis"] = float(lease.water_deposit_basis)

    db.flush()
    return created


def update_lease_optional_deposits(db, *, lease: Lease, prop: Property, org_id: str,
                                   values: dict):
    """
    On lease edit. Only the deposits named in `values` are touched.

    The deposit charge may sit on an earlier lease of the same tenancy (after a
    Bundle 2 transfer), so it is looked up across the whole chain.

    Returns (old_values, new_values) for the activity log; both empty when
    nothing changed.
    """
    resolved = resolve_optional_deposits(values)
    if not resolved:
        return {}, {}
    _check_switched_on(prop, resolved, lease)

    chain_ids = tenancy_lease_ids(db, lease.id)
    old_log, new_log = {}, {}

    for kind, new_amount in resolved.items():
        if kind.startswith("_"):
            continue
        field, _, label = OPTIONAL_DEPOSITS[kind]
        old_amount = getattr(lease, field)
        old_amount = Decimal(str(old_amount)).quantize(CENT) if old_amount is not None else None

        charges = (
            db.query(Charge)
            .filter(
                Charge.lease_id.in_(chain_ids),
                Charge.charge_type == "deposit",
                Charge.deposit_kind == kind,
            )
            .order_by(Charge.created_at.asc())
            .all()
        )
        paid = sum((Decimal(str(c.amount_paid or 0)) for c in charges), Decimal("0"))

        water_inputs_changed = kind == "water" and (
            resolved.get("_water_rate") != lease.water_deposit_rate
            or resolved.get("_water_basis") != lease.water_deposit_basis
        )
        if new_amount == old_amount and not water_inputs_changed:
            continue

        if new_amount is None:
            if paid > 0:
                raise DepositError(
                    f"{label} can't be cleared: {paid:,.2f} has already been paid on it."
                )
            for c in charges:
                db.delete(c)
        else:
            if new_amount < paid:
                raise DepositError(
                    f"{label} can't go below {paid:,.2f}, the amount already paid on it."
                )
            if charges:
                # One charge per kind is the normal case. If there are
                # several, keep the first and fold the rest into it.
                keep = charges[0]
                for extra in charges[1:]:
                    db.delete(extra)
                keep.amount = new_amount
                keep.updated_at = datetime.utcnow()
            else:
                db.add(_new_deposit_charge(org_id, lease.id, new_amount, kind))

        old_log[field] = float(old_amount) if old_amount is not None else None
        new_log[field] = float(new_amount) if new_amount is not None else None
        if kind == "water":
            old_log["water_deposit_rate"] = float(lease.water_deposit_rate) if lease.water_deposit_rate is not None else None
            old_log["water_deposit_basis"] = float(lease.water_deposit_basis) if lease.water_deposit_basis is not None else None
            new_log["water_deposit_rate"] = float(resolved["_water_rate"]) if resolved.get("_water_rate") is not None else None
            new_log["water_deposit_basis"] = float(resolved["_water_basis"]) if resolved.get("_water_basis") is not None else None

    if not new_log and not old_log:
        return {}, {}

    _apply_to_lease(lease, {k: v for k, v in resolved.items()
                            if k.startswith("_") or OPTIONAL_DEPOSITS[k][0] in new_log})
    db.flush()
    return old_log, new_log
