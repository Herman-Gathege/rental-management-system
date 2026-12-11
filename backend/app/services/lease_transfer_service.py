# backend/app/services/lease_transfer_service.py
"""
Transfer a tenant between units (Bundle 2).

One function, transfer_lease(), moves a tenant from their current unit to a
vacant unit in the same property without ending the tenancy:

  1. The old lease becomes status "transferred", end_date = transfer date.
  2. A new active lease is created on the target unit for the SAME tenant,
     linked back via transferred_from_lease_id.
  3. No new deposit charge. The new lease carries the same deposit_amount for
     display; the existing deposit charge (and its payments) settle across the
     tenancy chain in billing_service.
  4. Balance carries over unchanged. Nothing is moved or invented —
     billing_service settles rent across the chain, so credit and arrears
     follow the tenant.
  5. A draft move-in inspection is opened on the new lease.
  6. One activity-log entry: tenant, old unit -> new unit, date, rent, user.

The function only stages changes in the caller's session; the route commits.
If anything raises, the route rolls back and nothing is saved — the transfer
is all-or-nothing.

Locked decisions (Anne, 11 Dec 2026):
  - Money: link the leases (tenancy chain), don't move or re-enter it.
  - Old lease status: "transferred".
  - Target units: vacant units in the SAME property only.
  - Transfer date: chosen by the user; not in the future, not before the old
    lease started.
  - Rent: entered in the dialog (pre-filled from the target unit).
  - Billing: the current month's rent stays on the old lease. Monthly billing
    skips the new lease for any month already billed on the chain
    (charges.generate_monthly_charges), so the new unit is billed from the
    next month.
  - Who: Landlord + Property Manager (enforced in the route).
  - No WhatsApp message on transfer.
"""
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.models.lease import Lease
from app.models.property import Property
from app.models.tenant import Tenant
from app.models.unit import Unit
from app.services.audit_service import log_action
from app.services.billing_service import (
    deposit_remaining,
    recompute_lease_settlement,
    tenancy_rent_balance,
)
from app.services.inspection_service import create_inspection_for_lease


class TransferError(Exception):
    """A transfer rule was broken. status_code is what the route returns."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def transfer_lease(
    db: Session,
    *,
    organization_id: str,
    user_id: str,
    lease_id: str,
    target_unit_id: str,
    rent_amount,
    effective_date: date,
) -> dict:
    """Stage the transfer in `db` and return a summary. Does NOT commit."""

    # ── Old lease ──
    old = (
        db.query(Lease)
        .filter(Lease.id == lease_id, Lease.organization_id == organization_id)
        .first()
    )
    if not old:
        raise TransferError("Lease not found", 404)
    if old.status != "active":
        raise TransferError("Only an active lease can be transferred.")

    old_unit = db.query(Unit).filter(Unit.id == old.unit_id).first()
    tenant = db.query(Tenant).filter(Tenant.id == old.tenant_id).first()
    if not old_unit or not tenant:
        raise TransferError("Lease is missing its unit or tenant.", 400)

    # ── Target unit: same org, same property, active, vacant ──
    new_unit = (
        db.query(Unit)
        .join(Property, Property.id == Unit.property_id)
        .filter(Unit.id == target_unit_id, Property.organization_id == organization_id)
        .first()
    )
    if not new_unit:
        raise TransferError("Target unit not found", 404)
    if new_unit.id == old_unit.id:
        raise TransferError("The tenant is already in this unit.")
    if new_unit.property_id != old_unit.property_id:
        raise TransferError("Tenants can only be transferred to a unit in the same property.")
    if new_unit.is_active is False:
        raise TransferError("That unit is inactive.")

    occupied = (
        db.query(Lease.id)
        .filter(Lease.unit_id == new_unit.id, Lease.status == "active")
        .first()
    )
    if occupied:
        raise TransferError("That unit already has an active lease.")

    # ── Date ──
    if effective_date > date.today():
        raise TransferError("The transfer date can't be in the future.")
    if old.start_date and effective_date < old.start_date:
        raise TransferError(
            f"The transfer date can't be before the lease started ({old.start_date})."
        )

    # ── Rent ──
    try:
        new_rent = Decimal(str(rent_amount)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        raise TransferError("Rent amount is not a valid number.")
    if new_rent <= 0:
        raise TransferError("Rent amount must be greater than 0.")

    # Snapshot the tenant's money BEFORE the transfer, for the audit entry and
    # so the response can prove nothing changed.
    balance_before = tenancy_rent_balance(db, old.id)

    original_end_date = old.end_date
    old_rent = old.rent_amount

    # ── 1. Close the old lease ──
    old.status = "transferred"
    old.end_date = effective_date

    # ── 2. Open the new lease, linked back ──
    new = Lease(
        id=str(uuid.uuid4()),
        organization_id=organization_id,
        unit_id=new_unit.id,
        tenant_id=old.tenant_id,
        start_date=effective_date,
        # Keep the contractual end date if it is still in the future.
        end_date=original_end_date if (original_end_date and original_end_date > effective_date) else None,
        move_in_date=effective_date,
        rent_amount=new_rent,
        # Same deposit, shown on the new lease. NO new deposit charge: the
        # existing one settles across the tenancy chain.
        deposit_amount=old.deposit_amount or 0,
        # Bundle 3: optional deposits carry over the same way — shown on the
        # new lease, settled through the existing charges on the chain.
        water_deposit=old.water_deposit,
        water_deposit_rate=old.water_deposit_rate,
        water_deposit_basis=old.water_deposit_basis,
        garbage_deposit=old.garbage_deposit,
        electricity_deposit=old.electricity_deposit,
        service_charge_deposit=old.service_charge_deposit,
        billing_day=old.billing_day or 1,
        signed_on_behalf_of=old.signed_on_behalf_of,
        status="active",
        custom_fields=list(old.custom_fields or []),
        transferred_from_lease_id=old.id,
    )
    db.add(new)
    db.flush()

    # ── 3. Move-in inspection draft for the new unit ──
    inspection = create_inspection_for_lease(
        db=db,
        lease_id=new.id,
        organization_id=organization_id,
        inspection_type="move_in",
        inspector_user_id=user_id,
    )

    # ── 4. Re-settle the whole chain ──
    recompute_lease_settlement(db, new.id)
    db.flush()

    balance_after = tenancy_rent_balance(db, new.id)
    deposit_due_after = deposit_remaining(db, new.id)

    # Safety net: the transfer must not gain or lose money. Rent balance is
    # computed from raw charge/payment totals, so it must be identical. If it
    # ever isn't, raise so the route rolls the whole thing back. (The deposit
    # figure uses settled amounts, which recompute may legitimately refresh,
    # so it is reported but not compared.)
    if abs(balance_after - balance_before) > 0.01:
        raise TransferError(
            "Transfer stopped: the tenant's balance would have changed. Nothing was saved.",
            500,
        )

    # ── 5. Activity log ──
    log_action(
        db=db,
        organization_id=organization_id,
        user_id=user_id,
        action="transfer",
        entity_type="lease",
        entity_id=new.id,
        description=(
            f"Transferred {tenant.full_name} from unit {old_unit.name} to unit "
            f"{new_unit.name} on {effective_date.isoformat()}"
        ),
        old_values={
            "lease_id": old.id,
            "unit": old_unit.name,
            "rent_amount": old_rent,
            "status": "active",
        },
        new_values={
            "lease_id": new.id,
            "unit": new_unit.name,
            "rent_amount": new_rent,
            "transfer_date": effective_date,
            "old_lease_status": "transferred",
            "rent_balance": balance_after,
            "deposit_outstanding": deposit_due_after,
            "move_in_inspection_id": inspection.id,
        },
    )

    return {
        "old_lease": old,
        "new_lease": new,
        "old_unit": old_unit,
        "new_unit": new_unit,
        "tenant": tenant,
        "rent_balance": balance_after,
        "deposit_outstanding": deposit_due_after,
    }
