"""Inbound email pipeline (Resend) — Phase D15C.

Tests call the handler directly with a test session, mirroring the pattern in
test_role_scoping.py. resend SDK calls are monkeypatched so no network is
required.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.api.routes import email_inbound as email_inbound_route
from app.services.messaging import email_inbound_handler
from app.models.message import Message
from app.models.ticket import Ticket
from app.models.payment_review_item import PaymentReviewItem


class _FakeEmail:
    def __init__(self, text=None, html=None, sender="tenant@example.com", subject="Receipt"):
        self.text = text
        self.html = html
        self.from_ = sender
        self.subject = subject


def _world(db, org_id):
    from app.models.organization import Organization
    from app.models.tenant import Tenant
    from app.core.encryption import blind_index
    org = Organization(id=org_id, name="Test Org", owner_id="owner-1")
    db.add(org)
    tenant = Tenant(id="tenant-1", organization_id=org_id, full_name="Jane Doe",
                    email="jane@example.com", email_hash=blind_index("jane@example.com"),
                    phone="+254700000000", phone_hash=blind_index("+254700000000"))
    db.add(tenant)
    db.flush()
    return tenant


import resend


def _stub_fetch(monkeypatch, text=None):
    monkeypatch.setattr(resend.Emails.Receiving, "get",
                        lambda email_id, params=None: _FakeEmail(text=text))


def _stub_send(monkeypatch):
    import app.services.messaging.email_inbound_handler as h
    monkeypatch.setattr(h, "send_notification", lambda *a, **k: None)


class _FakeRequest:
    def __init__(self, body: bytes):
        self._body = body

    async def body(self):
        return self._body


def _call_route(monkeypatch, db, body: bytes, svix_id="i1", svix_ts="t1", svix_sig="s1",
                org_id="org-email-9"):
    import asyncio
    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setenv("EMAIL_INBOUND_DEFAULT_ORG_ID", org_id)
    monkeypatch.setattr(resend.Emails.Receiving, "get",
                        lambda email_id, params=None: _FakeEmail())

    def boom(options):
        raise Exception("invalid signature")

    monkeypatch.setattr(resend.Webhooks, "verify", boom)
    coro = email_inbound_route.receive_email_inbound(
        request=_FakeRequest(body),
        svix_id=svix_id, svix_timestamp=svix_ts, svix_signature=svix_sig,
        db=db,
    )
    return asyncio.run(coro)


def test_payment_email_creates_message_ticket_review_item(db, monkeypatch):
    org_id = "org-email-1"
    _world(db, org_id)
    _stub_fetch(monkeypatch)
    _stub_send(monkeypatch)

    result = email_inbound_handler.handle_inbound_email(
        db=db, organization_id=org_id, email_id="email-1",
        sender="jane@example.com", subject="M-Pesa receipt",
        body="UDTQS2OHFR Confirmed. Ksh26,000.00 sent to LANDLORD NAME for account "
             "0100316372900 on 29/4/26 at 8:30 AM.",
    )

    msgs = db.query(Message).filter(Message.channel == "email").all()
    assert len(msgs) == 1
    assert msgs[0].provider_message_id == "email-1"
    tickets = db.query(Ticket).filter(Ticket.source == "email").all()
    assert len(tickets) == 1
    items = db.query(PaymentReviewItem).filter(PaymentReviewItem.source == "email").all()
    assert len(items) == 1
    assert items[0].extracted_reference == "UDTQS2OHFR"
    assert result["payment_review_item_id"] == items[0].id


def test_non_payment_email_ticket_only(db, monkeypatch):
    org_id = "org-email-2"
    _world(db, org_id)
    _stub_fetch(monkeypatch, text="Hello, my sink is leaking.")
    _stub_send(monkeypatch)

    email_inbound_handler.handle_inbound_email(
        db=db, organization_id=org_id, email_id="email-2",
        sender="jane@example.com", subject="Maintenance",
        body="Hello, my sink is leaking.",
    )

    assert db.query(Message).filter(Message.channel == "email").count() == 1
    assert db.query(Ticket).filter(Ticket.source == "email").count() == 1
    assert db.query(PaymentReviewItem).filter(PaymentReviewItem.source == "email").count() == 0


def test_duplicate_email_id_is_idempotent(db, monkeypatch):
    org_id = "org-email-3"
    _world(db, org_id)
    _stub_fetch(monkeypatch)
    _stub_send(monkeypatch)

    email_inbound_handler.handle_inbound_email(
        db=db, organization_id=org_id, email_id="email-dup",
        sender="jane@example.com", subject="M-Pesa receipt",
        body="UDTQS2OHFR Confirmed. Ksh26,000.00 sent to LANDLORD NAME for account "
             "0100316372900 on 29/4/26 at 8:30 AM.",
    )
    result = email_inbound_handler.handle_inbound_email(
        db=db, organization_id=org_id, email_id="email-dup",
        sender="jane@example.com", subject="M-Pesa receipt",
        body="UDTQS2OHFR Confirmed. Ksh26,000.00 sent to LANDLORD NAME for account "
             "0100316372900 on 29/4/26 at 8:30 AM.",
    )

    assert result["duplicate"] is True
    assert db.query(Message).filter(Message.provider_message_id == "email-dup").count() == 1
    msg_id = db.query(Message).filter(Message.provider_message_id == "email-dup").first().id
    assert db.query(PaymentReviewItem).filter(PaymentReviewItem.source_message_id == msg_id).count() == 1


def test_invalid_signature_returns_400(db, monkeypatch):
    with pytest.raises(HTTPException) as exc:
        _call_route(monkeypatch, db, b'{"type":"email.received","data":{"email_id":"e1"}}')
    assert exc.value.status_code == 400
