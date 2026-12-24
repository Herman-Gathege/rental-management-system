#backend\app\services\messaging\inbound_handler.py
"""
Inbound WhatsApp message handler.

This module owns the business logic that runs whenever Meta POSTs us a
webhook event. The HTTP route in `app/api/routes/webhooks.py` is a thin
shell — all the real work happens here so it can be unit-tested without
spinning up FastAPI.

Pipeline for a single inbound message:

    payload  ──► parse_message_payload()
                       │
                       ▼
              find Tenant by phone + organization_id (best-effort)
                       │
                       ▼
              persist Message (direction=incoming, status=received)
                       │
                       ▼
              create Ticket (linked to message + tenant + org)
                       │
                       ▼
              write audit_log entries
                       │
                       ▼
              commit
                       │
                       ▼
              parse for payment evidence
                       │
                       ▼
              if payment evidence: create PaymentReviewItem
                       │
                       ▼
              send appropriate confirmation:
                - payment_evidence_received  (if payment parsed w/ ref + amt)
                - ticket_received            (otherwise — generic ack)
                       │
                       ▼
              commit confirmation
                       │
                       ▼
              return summary dict for logging

Pipeline for a status update (sent / delivered / read / failed):

    payload  ──► parse_status_payload()
                       │
                       ▼
              find existing Message by provider_message_id
                       │
                       ▼
              update Message.status (with rank guard so out-of-order
              webhooks don't downgrade read → delivered)
                       │
                       ▼
              commit

Both pipelines swallow per-event exceptions so one bad event in a batch
doesn't poison the rest. The webhook endpoint always returns 200 to Meta
(per Meta's docs — non-2xx triggers retries that compound the problem).

Sprint 6 note: the tickets table was evolved (subject -> title, plus
property/assignee/priority/category/lifecycle fields). WhatsApp tickets keep
arriving uncategorized with source="whatsapp"; staff triage them in the hub.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.message import Message
from app.models.tenant import Tenant
from app.models.ticket import Ticket
from app.models.payment_review_item import PaymentReviewItem
from app.models.lease import Lease
from app.services.audit_service import log_action
from app.services.messaging import send_notification
from app.core.encryption import blind_index
from app.services.whatsapp_payment_parser import parse_whatsapp_payment

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────
# Payload parsing
# ─────────────────────────────────────────────────────────────────────────

def parse_message_payload(value: dict) -> list[dict]:
    """
    Extract inbound messages from a single `value` block in a Meta webhook.

    Meta delivers messages under:
        entry[].changes[].value.messages[]

    Each message looks roughly like:
        {
            "from": "254712345678",
            "id":   "wamid.HBg...",
            "timestamp": "1716123456",
            "type": "text",
            "text": { "body": "hello" }
        }

    Returns a list of normalized dicts. Non-text messages (image, audio,
    interactive, etc.) are still captured with a placeholder body so we
    don't lose the audit trail; richer handling lands in a later phase.
    """
    messages = value.get("messages") or []
    contacts = value.get("contacts") or []

    # Build phone → display-name lookup from the contacts array
    name_by_phone: dict[str, str] = {}
    for c in contacts:
        wa_id = c.get("wa_id")
        profile = c.get("profile") or {}
        if wa_id and profile.get("name"):
            name_by_phone[wa_id] = profile["name"]

    parsed: list[dict] = []
    for m in messages:
        msg_type = m.get("type", "unknown")
        from_phone = m.get("from", "")

        # Extract body based on message type
        if msg_type == "text":
            body = (m.get("text") or {}).get("body", "")
        elif msg_type in {"image", "audio", "video", "document", "sticker"}:
            media = m.get(msg_type) or {}
            caption = media.get("caption", "")
            body = caption or f"[{msg_type} message — media not yet supported]"
        elif msg_type == "interactive":
            interactive = m.get("interactive") or {}
            kind = interactive.get("type", "")
            if kind == "button_reply":
                body = (interactive.get("button_reply") or {}).get("title", "")
            elif kind == "list_reply":
                body = (interactive.get("list_reply") or {}).get("title", "")
            else:
                body = f"[interactive: {kind}]"
        else:
            body = f"[{msg_type} message]"

        # Meta sends timestamp as a unix-seconds string
        try:
            ts = datetime.utcfromtimestamp(int(m.get("timestamp", "0")))
        except (TypeError, ValueError):
            ts = datetime.utcnow()

        # Meta includes the destination phone_number_id once per value block
    # (in value.metadata.phone_number_id).  Every message in this batch
    # shares it.  We attach it to each parsed message so downstream code —
    # particularly organization resolution — has the information needed to
    # route the webhook to the correct tenant org.
    metadata = value.get("metadata") or {}
    phone_number_id = metadata.get("phone_number_id")

    parsed.append({
            "provider_message_id": m.get("id"),
            "from_phone": from_phone,
            "sender_name": name_by_phone.get(from_phone),
            "message_type": msg_type,
            "body": body,
            "timestamp": ts,
            "phone_number_id": phone_number_id,
        })

    return parsed


def parse_status_payload(value: dict) -> list[dict]:
    """
    Extract delivery status updates from a `value` block.

    Meta delivers statuses under:
        entry[].changes[].value.statuses[]

    Each status looks like:
        {
            "id": "wamid.HBg...",            # the original outbound message id
            "status": "delivered",            # sent | delivered | read | failed
            "timestamp": "1716123456",
            "recipient_id": "254712345678",
            "errors": [...]                   # only on failed
        }
    """
    statuses = value.get("statuses") or []
    parsed: list[dict] = []
    for s in statuses:
        try:
            ts = datetime.utcfromtimestamp(int(s.get("timestamp", "0")))
        except (TypeError, ValueError):
            ts = datetime.utcnow()

        errors = s.get("errors") or []
        error_msg = None
        if errors:
            first = errors[0] or {}
            error_msg = first.get("message") or first.get("title") or str(first)

        parsed.append({
            "provider_message_id": s.get("id"),
            "status": s.get("status"),
            "timestamp": ts,
            "recipient": s.get("recipient_id"),
            "error": error_msg,
        })

    return parsed


# ─────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────

def _normalize_phone(phone: str) -> str:
    """
    Normalize a phone number to E.164 format with leading '+'.

    Meta strips the '+' from inbound payloads (you get "254712345678",
    not "+254712345678"). Our tenants are stored with '+' in Phase 1.
    Re-attach it so the equality match works.
    """
    if not phone:
        return phone
    phone = phone.strip()
    if phone.startswith("+"):
        return phone
    # Meta wa_id is always digits-only in E.164 form (just missing the +)
    return f"+{phone}"


def _find_tenant_by_phone(
    db: Session,
    organization_id: str,
    phone: str,
) -> Optional[Tenant]:
    """
    Best-effort tenant lookup by phone number, scoped to the organization.

    Returns None if no match — the ticket is still created with
    tenant_id=null so staff can triage.

    Tenant.phone and Tenant.alternative_phone are encrypted (Fernet), so
    equality comparison against the plaintext is meaningless. We instead
    compute blind indexes for the normalized incoming phone and compare
    against Tenant.phone_hash / Tenant.alternative_phone_hash.

    We try multiple normalized forms to maximise match rate:
      - E.164 with '+' (e.g. +254725123456)
      - digits-only (e.g. 254725123456)
    This mirrors the tenant search filter behaviour in tenants.py.
    """
    if not phone:
        return None

    normalized = _normalize_phone(phone)
    digits_only = re.sub(r"[^\d]", "", phone)

    candidates = [normalized]
    if digits_only and digits_only not in candidates:
        candidates.append(digits_only)

    hashes = [blind_index(c) for c in candidates if c]
    hashes = [h for h in hashes if h]
    if not hashes:
        return None

    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.organization_id == organization_id,
            or_(
                Tenant.phone_hash.in_(hashes),
                Tenant.alternative_phone_hash.in_(hashes),
            ),
        )
        .first()
    )
    return tenant


def _persist_inbound_message(
    db: Session,
    organization_id: str,
    parsed: dict,
    tenant_id: Optional[str],
) -> tuple[Message, bool]:
    """
    Save an inbound message to the messages table.

    Idempotent on provider_message_id: if Meta retries the webhook (which
    happens often), we don't create duplicates.

    Returns (message, is_new).
    """
    existing = (
        db.query(Message)
        .filter(Message.provider_message_id == parsed["provider_message_id"])
        .first()
    )
    if existing:
        return existing, False

    msg = Message(
        id=str(uuid.uuid4()),
        organization_id=organization_id,
        phone_number=_normalize_phone(parsed["from_phone"]),
        direction="incoming",
        message_type="ticket",  # Phase 2: all inbound messages create tickets
        content=parsed["body"],
        status="received",
        channel="whatsapp",
        provider_message_id=parsed["provider_message_id"],
        tenant_id=tenant_id,
    )
    db.add(msg)
    db.flush()  # populate msg.id without committing the whole batch yet
    return msg, True


def _create_ticket_from_message(
    db: Session,
    organization_id: str,
    message: Message,
    tenant_id: Optional[str],
    body: str,
    source_phone: str,
) -> Ticket:
    """
    Create a ticket from an inbound message body.

    Title = first 80 chars of body, single-line, trimmed.

    Sprint 6: the column is now `title` (was `subject`). property_id /
    category / created_by are left null — a WhatsApp ticket is uncategorized
    and unassigned to a property until staff triage it in the hub. source
    stays "whatsapp" so it's distinguishable from user-created tickets.
    """
    title = (body or "").replace("\n", " ").strip()
    if not title:
        title = "(empty message)"
    if len(title) > 80:
        title = title[:77] + "..."

    ticket = Ticket(
        id=str(uuid.uuid4()),
        organization_id=organization_id,
        tenant_id=tenant_id,
        source_phone=source_phone,
        source_message_id=message.id,
        title=title,
        description=body or "",
        status="open",
        source="whatsapp",
    )
    db.add(ticket)
    db.flush()

    # Link the message back to the ticket it created (set on the same row,
    # no second INSERT — just an UPDATE column in the same transaction).
    message.ticket_id = ticket.id
    return ticket


def _send_ticket_confirmation(
    db: Session,
    organization_id: str,
    phone: str,
    ticket_id: str,
    tenant_id: Optional[str],
) -> None:
    """
    Fire the 'ticket_received' template back to the sender.

    Failures are logged but never re-raised: the ticket has already been
    created and committed, so we shouldn't fail the webhook over a
    confirmation send. The send itself persists a Message row via
    messaging_service, so the failure is also captured there.
    """
    try:
        send_notification(
            db=db,
            organization_id=organization_id,
            phone_number=_normalize_phone(phone),
            template_name="ticket_received",
            variables={"ticket_id": str(ticket_id)[:8]},  # short ID for UX
            tenant_id=tenant_id,
            message_type="notification",
            channel="whatsapp",
        )
        db.commit()
    except Exception as exc:  # noqa: BLE001 — we genuinely want to swallow
        logger.exception(
            "Failed to send ticket_received confirmation for ticket %s: %s",
            ticket_id, exc,
        )
        db.rollback()


def _send_payment_evidence_ack(
    db: Session,
    organization_id: str,
    phone: str,
    tenant: Optional[Tenant],
    review_item: PaymentReviewItem,
) -> bool:
    """
    Fire the 'payment_evidence_received' template when a tenant forwards an
    M-Pesa confirmation SMS that we've successfully parsed.

    Returns True on successful send, False otherwise. Failures are logged
    but never re-raised (same policy as _send_ticket_confirmation).

    Sent INSTEAD OF the generic ticket_received ack so tenants don't get
    two confirmations for the same forward.
    """
    try:
        amount_val = float(review_item.amount or 0)
        send_notification(
            db=db,
            organization_id=organization_id,
            phone_number=_normalize_phone(phone),
            template_name="payment_evidence_received",
            variables={
                "tenant_name": tenant.full_name if tenant else "there",
                "amount": f"{amount_val:,.0f}",
                "reference": review_item.reference or "—",
            },
            tenant_id=tenant.id if tenant else None,
            message_type="notification",
            channel="whatsapp",
        )
        db.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "Failed to send payment_evidence_received for review item %s: %s",
            review_item.id, exc,
        )
        db.rollback()
        return False


# ─────────────────────────────────────────────────────────────────────────
# WhatsApp payment-evidence helpers
# ─────────────────────────────────────────────────────────────────────────

def _resolve_active_lease(db: Session, organization_id: str, tenant_id: str) -> tuple[Optional[str], Optional[str]]:
    """Return (lease_id, flag_reason) for the tenant's active lease.

    If exactly one active lease exists, returns (lease_id, None).
    If multiple active leases exist, returns (None, "multiple_leases").
    If no active lease exists, returns (None, "no_active_lease").
    """
    active_leases = (
        db.query(Lease)
        .filter(
            Lease.tenant_id == tenant_id,
            Lease.organization_id == organization_id,
            Lease.status == "active",
        )
        .all()
    )
    if len(active_leases) == 1:
        return active_leases[0].id, None
    if len(active_leases) > 1:
        return None, "multiple_leases"
    return None, "no_active_lease"


def _create_payment_review_item(
    db: Session,
    organization_id: str,
    message: Message,
    tenant: Optional[Tenant],
    parsed: dict,
    parser_result: dict,
) -> Optional[PaymentReviewItem]:
    """Create a PaymentReviewItem from WhatsApp payment evidence.

    Returns the created item, or None if creation is skipped or fails
    (logged, not raised).

    Duplicate protection (idempotency key = source_message_id):
      A given WhatsApp Message row should only ever produce ONE
      PaymentReviewItem, regardless of how many duplicate webhooks Meta
      delivers.  We therefore check for ANY existing review item on the
      same source_message_id (not only pending_review) and skip creation
      if one already exists.

      We also check the extracted reference: if a DIFFERENT message
      carries the same reference and a pending_review item already exists
      for it, we skip creation to avoid double-counting.
    """
    try:
        payer_phone = _normalize_phone(parsed["from_phone"])
        payer_phone_hash = blind_index(payer_phone)

        # Duplicate guard: any status — a message maps to at most one
        # PaymentReviewItem, so if one already exists for this message
        # we must not create another.
        existing = (
            db.query(PaymentReviewItem)
            .filter(
                PaymentReviewItem.organization_id == organization_id,
                PaymentReviewItem.source == "whatsapp",
                PaymentReviewItem.source_message_id == message.id,
            )
            .first()
        )
        if existing:
            logger.info(
                "Payment review item already exists for message %s "
                "(id=%s, status=%s) — skipping creation",
                message.id, existing.id, existing.status,
            )
            return None

        # Duplicate guard: same reference already pending.
        ref = parser_result.get("reference")
        if ref:
            existing_ref = (
                db.query(PaymentReviewItem)
                .filter(
                    PaymentReviewItem.organization_id == organization_id,
                    PaymentReviewItem.reference == ref,
                    PaymentReviewItem.status == "pending_review",
                )
                .first()
            )
            if existing_ref:
                return None

        tenant_id = tenant.id if tenant else None
        lease_id = None
        flag_reason = "manual_flag"

        if tenant_id:
            lease_id, lease_flag = _resolve_active_lease(db, organization_id, tenant_id)
            if lease_flag:
                flag_reason = lease_flag

        amount = parser_result.get("amount") or 0
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            amount = 0

        item = PaymentReviewItem(
            id=str(uuid.uuid4()),
            organization_id=organization_id,
            source="whatsapp",
            source_message_id=message.id,
            tenant_id=tenant_id,
            lease_id=lease_id,
            amount=amount,
            reference=ref,
            payer_phone=payer_phone,
            payer_phone_hash=payer_phone_hash,
            payer_name=parsed.get("sender_name"),
            raw_transaction=parsed["body"],
            extracted_reference=ref,
            extracted_amount=parser_result.get("amount"),
            message_timestamp=parsed.get("timestamp"),
            status="pending_review",
            flag_reason=flag_reason,
            created_by_user_id=None,
        )
        db.add(item)
        db.flush()
        return item

    except Exception as exc:  # noqa: BLE001 — never break the webhook
        logger.exception(
            "Failed to create payment review item for message %s: %s",
            message.id, exc,
        )
        db.rollback()
        return None


# ─────────────────────────────────────────────────────────────────────────
# Public entrypoints
# ─────────────────────────────────────────────────────────────────────────

def handle_inbound_message(
    db: Session,
    organization_id: str,
    parsed: dict,
) -> dict[str, Any]:
    """
    Full pipeline for a single inbound message.

    Returns a dict suitable for logging:
        {
            "message_id": str,
            "ticket_id": str | None,
            "tenant_id": str | None,
            "duplicate": bool,
            "payment_review_item_id": str | None,
        }
    """
    # 1) Find tenant first (informs whether the inbound message row
    #    can be linked to a tenant from the start)
    tenant = _find_tenant_by_phone(db, organization_id, parsed["from_phone"])
    tenant_id = tenant.id if tenant else None

    # 2) Persist message (idempotent — returns existing row on duplicate webhook)
    message, is_new = _persist_inbound_message(
        db=db,
        organization_id=organization_id,
        parsed=parsed,
        tenant_id=tenant_id,
    )

    if not is_new:
        # Duplicate webhook — Meta retried delivery.  The Message and Ticket
        # rows already exist from the first attempt and must NOT be duplicated.
        #
        # However, payment-evidence processing may not have completed on the
        # first attempt (e.g. confirmation failure rolled back the review item,
        # or the first webhook was interrupted mid-flow).  We therefore do NOT
        # return early — we continue to payment processing so that incomplete
        # work can be retried idempotently.
        #
        # _create_payment_review_item has its own duplicate guard (checks for
        # any existing review item on this message) so we won't create a
        # duplicate PaymentReviewItem.  The confirmation send below is best-
        # effort; a retry may produce a second confirmation message — that's
        # acceptable for webhook retries.
        logger.info(
            "Duplicate inbound webhook for message %s — message %s already "
            "exists; continuing payment processing",
            parsed["provider_message_id"], message.id,
        )
        # Fetch the existing ticket (created during the first webhook).
        ticket = (
            db.query(Ticket)
            .filter(Ticket.id == message.ticket_id)
            .first()
        ) if message.ticket_id else None
    else:
        # 3) Create ticket
        ticket = _create_ticket_from_message(
            db=db,
            organization_id=organization_id,
            message=message,
            tenant_id=tenant_id,
            body=parsed["body"],
            source_phone=_normalize_phone(parsed["from_phone"]),
        )

        # 4) Audit log entries — one for message received, one for ticket created.
        #    user_id=None because this is a system-triggered event (Meta webhook,
        #    not a logged-in user). Your audit_log model already allows nullable
        #    user_id.
        log_action(
            db=db,
            organization_id=organization_id,
            user_id=None,
            action="receive",
            entity_type="message",
            entity_id=message.id,
            description=(
                f"Inbound WhatsApp message from {parsed['from_phone']}"
                + (f" (tenant: {tenant.full_name})" if tenant else " (unknown sender)")
            ),
        )
        log_action(
            db=db,
            organization_id=organization_id,
            user_id=None,
            action="create",
            entity_type="ticket",
            entity_id=ticket.id,
            description=f"Ticket auto-created from WhatsApp message: {ticket.title}",
        )

        # 5) Commit everything together so message + ticket + audit are atomic.
        #    The confirmation send below will commit separately so a failed
        #    confirmation doesn't undo the ticket.
        db.commit()

    # 5a) If the message looks like payment evidence, create a pending
    #     PaymentReviewItem. This is additive and best-effort: a failure
    #     here must not break the webhook or roll back the ticket.
    #
    #     _create_payment_review_item has its own internal duplicate guard
    #     (checks for any existing review item on this message, regardless
    #     of status) and its own internal rollback on *creation* failure
    #     (to clean up the session).  We do NOT rollback here — if creation
    #     fails the function returns None and we simply skip the review item.
    review_item = None
    try:
        parser_result = parse_whatsapp_payment(parsed["body"])
    except Exception:  # noqa: BLE001
        logger.exception(
            "Payment parser failed for message %s", message.id,
        )
        parser_result = {"is_payment_evidence": False}

    if parser_result.get("is_payment_evidence"):
        try:
            review_item = _create_payment_review_item(
                db=db,
                organization_id=organization_id,
                message=message,
                tenant=tenant,
                parsed=parsed,
                parser_result=parser_result,
            )
            if review_item:
                logger.info(
                    "Created payment review item %s for WhatsApp message %s "
                    "(ref=%s, amount=%s, confidence=%s)",
                    review_item.id, message.id,
                    review_item.reference,
                    review_item.amount,
                    parser_result.get("confidence"),
                )
        except Exception:  # noqa: BLE001
            logger.exception(
                "Payment review item creation failed for message %s",
                message.id,
            )

        # ── Commit the PaymentReviewItem BEFORE attempting confirmation ──
        # This separates persistence from notification: a confirmation
        # failure must never roll back (or make it appear the review item
        # was never created).  The confirmation send below commits its own
        # outgoing message separately.
        if review_item:
            db.commit()

    # 6) Send the appropriate confirmation.
    #    If we've parsed a payment WITH both a reference AND a positive amount,
    #    send the payment-specific acknowledgment. Otherwise fall back to the
    #    generic ticket_received template so the sender still knows the message
    #    landed. Never send both — the tenant would get two confirmations for
    #    one forward.
    sent_payment_ack = False
    if (
        review_item is not None
        and review_item.reference
        and review_item.amount
        and float(review_item.amount) > 0
    ):
        sent_payment_ack = _send_payment_evidence_ack(
            db=db,
            organization_id=organization_id,
            phone=parsed["from_phone"],
            tenant=tenant,
            review_item=review_item,
        )

    if not sent_payment_ack:
        if ticket is not None:
            _send_ticket_confirmation(
                db=db,
                organization_id=organization_id,
                phone=parsed["from_phone"],
                ticket_id=ticket.id,
                tenant_id=tenant_id,
            )
        else:
            logger.warning(
                "Cannot send ticket_received confirmation for message %s — "
                "no ticket was created/linked",
                message.id,
            )

    logger.info(
        "Inbound WhatsApp processed: message_id=%s ticket_id=%s tenant_id=%s "
        "phone=%s payment_ack=%s duplicate=%s",
        message.id,
        ticket.id if ticket else None,
        tenant_id, parsed["from_phone"], sent_payment_ack, not is_new,
    )

    return {
        "message_id": message.id,
        "ticket_id": ticket.id if ticket else None,
        "tenant_id": tenant_id,
        "duplicate": not is_new,
        "payment_review_item_id": review_item.id if review_item else None,
    }


def handle_status_update(db: Session, parsed: dict) -> dict[str, Any]:
    """
    Update a previously-sent Message with a delivery status from Meta.

    Status progression per Meta:  sent → delivered → read
    Failed can happen at any point.

    We only move forward in that progression so out-of-order webhooks
    don't downgrade a "read" message back to "delivered".

    Note: status updates don't need org scoping — they're keyed by
    provider_message_id which is globally unique across all orgs.
    """
    msg = (
        db.query(Message)
        .filter(Message.provider_message_id == parsed["provider_message_id"])
        .first()
    )
    if not msg:
        logger.warning(
            "Status update for unknown message id %s — ignoring",
            parsed["provider_message_id"],
        )
        return {"updated": False, "reason": "unknown_message"}

    # Rank statuses so we never regress
    rank = {
        "queued": 0,
        "sent": 1,
        "delivered": 2,
        "read": 3,
        "failed": 99,  # terminal — wins over everything
    }
    new_status = parsed["status"]
    if new_status not in rank:
        logger.warning("Unknown status '%s' for message %s", new_status, msg.id)
        return {"updated": False, "reason": "unknown_status"}

    current_rank = rank.get(msg.status, -1)
    if rank[new_status] < current_rank and new_status != "failed":
        logger.debug(
            "Skipping out-of-order status %s for message %s (currently %s)",
            new_status, msg.id, msg.status,
        )
        return {"updated": False, "reason": "out_of_order"}

    msg.status = new_status
    if new_status == "failed" and parsed.get("error"):
        msg.error_message = parsed["error"]

    db.commit()
    return {"updated": True, "message_id": msg.id, "status": new_status}
