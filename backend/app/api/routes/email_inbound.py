from __future__ import annotations

import json
import logging
import os
import re

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.services.messaging import email_inbound_handler

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/email", tags=["Email Inbound"])


@router.post("/inbound")
async def receive_email_inbound(
    request: Request,
    svix_id: str | None = Header(default=None, alias="svix-id"),
    svix_timestamp: str | None = Header(default=None, alias="svix-timestamp"),
    svix_signature: str | None = Header(default=None, alias="svix-signature"),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    raw_str = raw_body.decode("utf-8", errors="replace")

    secret = os.getenv("RESEND_WEBHOOK_SECRET")
    if secret:
        try:
            import resend
            resend.Webhooks.verify({
                "payload": raw_str,
                "headers": {"id": svix_id or "", "timestamp": svix_timestamp or "", "signature": svix_signature or ""},
                "webhook_secret": secret,
            })
        except Exception as exc:
            logger.warning("invalid svix signature: %s", exc)
            raise HTTPException(status_code=400, detail="Invalid signature")

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        return {"status": "ignored", "reason": "invalid_json"}

    if payload.get("type") != "email.received":
        return {"status": "ignored", "reason": "not_email_received"}

    data = payload.get("data") or {}
    email_id = data.get("email_id")
    if not email_id:
        return {"status": "ignored", "reason": "no_email_id"}

    text = None
    html = None
    sender = data.get("from")
    subject = data.get("subject")
    try:
        import resend
        resend.api_key = os.getenv("RESEND_API_KEY")
        received = resend.Emails.Receiving.get(email_id)
        text = getattr(received, "text", None)
        html = getattr(received, "html", None)
        if not sender:
            sender = getattr(received, "from_", None) or getattr(received, "from", None)
        if not subject:
            subject = getattr(received, "subject", None)
    except Exception as exc:
        logger.exception("fetch email failed: %s", exc)
        return {"status": "ok"}

    body = text
    if not body and html:
        body = re.sub(r"<[^>]+>", " ", html)

    org_id = os.getenv("EMAIL_INBOUND_DEFAULT_ORG_ID")
    if not org_id:
        logger.warning("no default org id; skip")
        return {"status": "ok"}

    email_inbound_handler.handle_inbound_email(
        db=db, organization_id=org_id, email_id=email_id,
        sender=sender or "", subject=subject or "", body=body or "",
    )
    db.commit()
    return {"status": "ok"}
