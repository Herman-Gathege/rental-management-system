#backend\app\api\routes\payment_reconciliation.py
"""
Payment reconciliation endpoints — Sprint 7 cleanup (Batch 3).

Landlord + Finance only (money handling).

Dec 2026 role scoping: finance only sees and acts on review items for leases
in their assigned properties, plus items not yet matched to any lease (those
are unassigned money that someone has to match). Applying an item to a lease
outside their properties is refused.

  POST   /payments/reconciliation                    → bulk save items
  GET    /payments/reconciliation                    → list (default: pending_review only)
  GET    /payments/reconciliation/{item_id}          → single item
  POST   /payments/reconciliation/{item_id}/apply    → create Payment, mark applied
  POST   /payments/reconciliation/{item_id}/reject   → mark rejected
  DELETE /payments/reconciliation/{item_id}          → hard delete (not applied)

NOTE on route ordering: main.py includes this router BEFORE payments_router
because `payments_router` has a greedy `GET /{payment_id}` handler that would
otherwise swallow `GET /payments/reconciliation` and return "Payment not
found".
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_money_role
from app.services import payment_reconciliation_service as rec
from app.services.messaging import notify_payment_received
from app.services.access_scope import visible_lease_ids


def _scope_filter(db, user, membership):
    """Returns a function: item -> True if the caller may see/act on it."""
    allowed = visible_lease_ids(db, user, membership)
    allowed_set = None if allowed is None else set(allowed)

    def in_scope(lease_id):
        return allowed_set is None or lease_id is None or lease_id in allowed_set
    return in_scope


def _get_scoped_item(db, user, membership, item_id):
    item = rec.get_review_item(db, membership.organization_id, item_id)
    if not _scope_filter(db, user, membership)(getattr(item, "lease_id", None)):
        raise HTTPException(status_code=404, detail="Review item not found")
    return item

router = APIRouter(
    prefix="/payments/reconciliation",
    tags=["Payments - Reconciliation"],
)


# ─── Schemas ─────────────────────────────────────────────────────────────

class ReviewItemInput(BaseModel):
    amount: float
    payment_date: Optional[date] = None
    reference: Optional[str] = None
    payer_phone: Optional[str] = None
    payer_name: Optional[str] = None
    raw_transaction: Optional[str] = None
    tenant_id: Optional[str] = None
    lease_id: Optional[str] = None
    flag_reason: str
    notes: Optional[str] = None


class SaveReviewItemsPayload(BaseModel):
    items: List[ReviewItemInput]


class ApplyReviewItemPayload(BaseModel):
    tenant_id: str
    lease_id: str
    amount: float
    payment_date: date
    reference: Optional[str] = None
    payment_method: str = "mpesa"
    payment_type: str = "rent"
    notes: Optional[str] = None
    notify: bool = False


class RejectReviewItemPayload(BaseModel):
    reason: Optional[str] = None


# ─── Endpoints ──────────────────────────────────────────────────────────

@router.post("")
def save_items(
    payload: SaveReviewItemsPayload,
    deps=Depends(require_money_role),
):
    user, membership, db = deps
    in_scope = _scope_filter(db, user, membership)
    if any(not in_scope(i.lease_id) for i in payload.items):
        raise HTTPException(status_code=404, detail="Lease not found")
    items_data = [i.dict() for i in payload.items]
    saved, skipped = rec.save_review_items(
        db, membership.organization_id, user.id, items_data
    )
    # Sprint 7 cleanup: return the skipped list too so the UI can explain
    # why 0 items were saved (already in queue, already recorded, etc.)
    # instead of leaving the user guessing.
    return {
        "saved_count": len(saved),
        "saved_items": [rec.to_dict(i) for i in saved],
        "skipped_count": len(skipped),
        "skipped": skipped,
    }


@router.get("")
def list_items(
    status: Optional[str] = Query(
        None,
        description="Filter: pending_review | applied | rejected | all. Default: pending_review.",
    ),
    source: Optional[str] = Query(
        None,
        description="Filter by source: whatsapp | email | csv. Default: all sources.",
    ),
    deps=Depends(require_money_role),
):
    user, membership, db = deps
    items = rec.list_review_items(
        db, membership.organization_id, status=status, source=source,
    )
    in_scope = _scope_filter(db, user, membership)
    return [rec.to_dict(i) for i in items if in_scope(getattr(i, "lease_id", None))]


@router.get("/{item_id}")
def get_item(
    item_id: str,
    deps=Depends(require_money_role),
):
    user, membership, db = deps
    item = _get_scoped_item(db, user, membership, item_id)
    return rec.to_dict(item)


@router.post("/{item_id}/apply")
def apply_item(
    item_id: str,
    payload: ApplyReviewItemPayload,
    background_tasks: BackgroundTasks,
    deps=Depends(require_money_role),
):
    user, membership, db = deps
    _get_scoped_item(db, user, membership, item_id)
    if not _scope_filter(db, user, membership)(payload.lease_id):
        raise HTTPException(status_code=404, detail="Lease not found")
    item, payment = rec.apply_review_item(
        db=db,
        organization_id=membership.organization_id,
        user_id=user.id,
        item_id=item_id,
        tenant_id=payload.tenant_id,
        lease_id=payload.lease_id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        reference=payload.reference,
        payment_method=payload.payment_method,
        payment_type=payload.payment_type,
        notes=payload.notes,
    )

    if payload.notify:
        background_tasks.add_task(notify_payment_received, payment.id)

    return {
        "item": rec.to_dict(item),
        "payment_id": payment.id,
    }


class FindWhatsAppMatchPayload(BaseModel):
    reference: Optional[str] = None
    tenant_id: Optional[str] = None
    amount: Optional[float] = None
    payment_date: Optional[date] = None


@router.post("/find-whatsapp-match")
def find_whatsapp_match(
    payload: FindWhatsAppMatchPayload,
    deps=Depends(require_money_role),
):
    user, membership, db = deps
    matches = rec.find_whatsapp_match(
        db=db,
        organization_id=membership.organization_id,
        reference=payload.reference,
        tenant_id=payload.tenant_id,
        amount=payload.amount,
        payment_date=payload.payment_date,
    )
    in_scope = _scope_filter(db, user, membership)
    return [rec.to_dict(m) for m in matches if in_scope(getattr(m, "lease_id", None))]


@router.post("/{item_id}/reject")
def reject_item(
    item_id: str,
    payload: RejectReviewItemPayload,
    deps=Depends(require_money_role),
):
    user, membership, db = deps
    _get_scoped_item(db, user, membership, item_id)
    item = rec.reject_review_item(
        db=db,
        organization_id=membership.organization_id,
        user_id=user.id,
        item_id=item_id,
        reason=payload.reason,
    )
    return rec.to_dict(item)


@router.delete("/{item_id}")
def delete_item(
    item_id: str,
    deps=Depends(require_money_role),
):
    user, membership, db = deps
    _get_scoped_item(db, user, membership, item_id)
    rec.delete_review_item(
        db=db,
        organization_id=membership.organization_id,
        user_id=user.id,
        item_id=item_id,
    )
    return {"message": "Review item deleted"}
