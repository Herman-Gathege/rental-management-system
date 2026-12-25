from __future__ import annotations

import logging
import os
import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.message import Message
from app.models.tenant import Tenant
from app.models.ticket import Ticket
from app.models.payment_review_item import PaymentReviewItem
from app.services.audit_service import log_action
from app.services.messaging import send_notification
from app.core.encryption import blind_index
from app.services.whatsapp_payment_parser import parse_whatsapp_payment

logger = logging.getLogger(__name__)


def _find_tenant_by_email(db: Session, organization_id: str, email: str) -> Optional[Tenant]:
    if not email:
        return None
    h = blind_index(email.strip().lower())
    if not h:
        return None
    return (
        db.query(Tenant)
        .filter(Tenant.organization_id == organization_id, Tenant.email_hash == h)
        .first()
    )


def handle_inbound_email(
    db: Session,
    organization_id: str,
    email_id: str,
    sender: str,
    subject: str,
    body: str,
) -> dict[str, Any]:
    try:
        tenant = _find_tenant_by_email(db, organization_id, sender)
        tenant_id = tenant.id if tenant else None
        tenant_name = tenant.full_name if tenant else "there"

        # idempotent persist
        existing = db.query(Message).filter(Message.provider_message_id == email_id).first()
        if existing:
            message = existing
            is_new = False
        else:
            message = Message(
                id=str(uuid.uuid4()),
                organization_id=organization_id,
                phone_number=sender,
                direction="incoming",
                message_type="ticket",
                content=body or subject or "",
                status="received",
                channel="email",
                provider_message_id=email_id,
                tenant_id=tenant_id,
            )
            db.add(message)
            db.flush()
            is_new = True

        if is_new:
            title = (body or subject or "").replace("\n", " ").strip()
            if not title:
                title = subject or "(empty email)"
            if len(title) > 80:
                title = title[:77] + "..."
            ticket = Ticket(
                id=str(uuid.uuid4()),
                organization_id=organization_id,
                tenant_id=tenant_id,
                source_phone=sender,
                source_message_id=message.id,
                title=title,
                description=body or subject or "",
                status="open",
                source="email",
            )
            db.add(ticket)
            db.flush()
            message.ticket_id = ticket.id
            # capture ids before commit so they survive session expiry
            message_id = message.id
            ticket_id = ticket.id
            log_action(db=db, organization_id=organization_id, user_id=None,
                       action="receive", entity_type="message", entity_id=message_id,
                       description=f"Inbound email from {sender}")
            log_action(db=db, organization_id=organization_id, user_id=None,
                       action="create", entity_type="ticket", entity_id=ticket_id,
                       description=f"Ticket auto-created from email: {ticket.title}")
            db.flush()
        else:
            message_id = message.id
            ticket_id = message.ticket_id
            ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first() if ticket_id else None

        # payment evidence
        review_item = None
        review_item_id = None
        try:
            parser_result = parse_whatsapp_payment(body or "")
        except Exception:
            parser_result = {"is_payment_evidence": False}
        if parser_result.get("is_payment_evidence"):
            try:
                existing_ri = db.query(PaymentReviewItem).filter(
                    PaymentReviewItem.organization_id == organization_id,
                    PaymentReviewItem.source == "email",
                    PaymentReviewItem.source_message_id == message.id,
                ).first()
                if not existing_ri:
                    ref = parser_result.get("reference")
                    amount = parser_result.get("amount")
                    try:
                        amount_f = float(amount) if amount is not None else 0
                    except (TypeError, ValueError):
                        amount_f = 0
                    # capture scalars before commit (session expires objects after commit)
                    ri_reference = ref
                    ri_amount = amount_f
                    item = PaymentReviewItem(
                        id=str(uuid.uuid4()),
                        organization_id=organization_id,
                        source="email",
                        source_message_id=message_id,
                        tenant_id=tenant_id,
                        amount=amount_f,
                        reference=ref,
                        payer_name=None,
                        raw_transaction=body or "",
                        extracted_reference=ref,
                        extracted_amount=parser_result.get("amount"),
                        status="pending_review",
                        flag_reason="manual_flag",
                    )
                    db.add(item)
                    db.flush()
                    review_item = item
                    review_item_id = review_item.id
                    db.flush()
            except Exception:
                db.rollback()

        # confirmation
        sent = False
        if review_item is not None and ri_reference and ri_amount and float(ri_amount) > 0:
            try:
                send_notification(db=db, organization_id=organization_id,
                                 phone_number=sender, template_name="payment_evidence_received",
                                 variables={"tenant_name": tenant_name,
                                            "amount": f"{float(ri_amount):,.0f}",
                                            "reference": ri_reference or "—"},
                                  tenant_id=tenant_id, message_type="notification", channel="email")
                db.flush()
                sent = True
            except Exception:
                db.rollback()
        if not sent and ticket is not None:
            try:
                send_notification(db=db, organization_id=organization_id,
                                 phone_number=sender, template_name="ticket_received",
                                 variables={"ticket_id": str(ticket_id)[:8]},
                                  tenant_id=tenant_id, message_type="notification", channel="email")
                db.flush()
            except Exception:
                db.rollback()

        return {"message_id": message_id, "ticket_id": ticket_id,
                "tenant_id": tenant_id, "duplicate": not is_new,
                "payment_review_item_id": review_item_id}
    except Exception as exc:
        logger.exception("email inbound handler failed: %s", exc)
        db.rollback()
        return {"error": str(exc)}


def resolve_organization_fallback(db: Session) -> Optional[str]:
    val = os.getenv("EMAIL_INBOUND_DEFAULT_ORG_ID")
    return val
