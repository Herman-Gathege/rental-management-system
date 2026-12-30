# backend/app/services/unit_availability.py
"""
Dec 2026: blocked units can't take a tenant.

A unit whose status is "blocked" or "under_repair" (see models/unit.py) can't
get a new lease — through Create Lease, a tenant transfer, or the bulk tenant
upload. One helper so every path gives the same message, including the
landlord's reason note when there is one.
"""
from typing import Optional

from app.models.unit import UNBILLED_STATUSES

STATUS_LABELS = {"blocked": "blocked", "under_repair": "under repair"}


def unit_block_reason(unit) -> Optional[str]:
    """Message explaining why this unit can't take a tenant, or None if it can."""
    if unit is None:
        return None
    status = (getattr(unit, "status", None) or "available").lower()
    if status not in UNBILLED_STATUSES:
        return None
    label = STATUS_LABELS.get(status, status.replace("_", " "))
    note = (getattr(unit, "status_note", None) or "").strip()
    reason = f" ({note})" if note else ""
    return (
        f"Unit {unit.name} is {label}{reason}. A tenant can't be added until "
        "it's set back to Available on Edit Unit."
    )
