# backend/tests/api/test_landlord_email_alerts.py
"""Dec 2026: landlord in-app alerts are also emailed to the landlord's
sign-up email (switchable) and copied to the organization's optional
notification email. Non-landlords get nothing new.
Each test ends with at most one refused call."""
import uuid

import pytest
from fastapi import HTTPException

from app.api.routes.organizations import (
    get_notification_settings,
    update_notification_settings,
)
from app.models.users import User
from app.schemas.organization import NotificationSettingsUpdate
from app.services.landlord_email_alerts import (
    clean_notification_email,
    deliver_alert_emails,
)


class FakeSend:
    def __init__(self):
        self.sent = []

    def __call__(self, to, subject, content):
        self.sent.append((to, subject, content))
        return True

    @property
    def to(self):
        return [t for t, _, _ in self.sent]


def _item(org, user, title="New ticket #abc12345", body="Leaking tap"):
    return {"organization_id": org.id, "user_id": user.id, "title": title,
            "body": body, "notification_type": "ticket_created"}


def _outsider(db):
    u = User(id=str(uuid.uuid4()), email=f"pm-{uuid.uuid4().hex[:6]}@example.com",
             password_hash="x", is_active=True)
    db.add(u)
    db.flush()
    return u


def test_clean_notification_email():
    assert clean_notification_email("  Info@Company.co.ke ") == "info@company.co.ke"
    assert clean_notification_email("") is None
    assert clean_notification_email(None) is None
    with pytest.raises(ValueError):
        clean_notification_email("not-an-email")


def test_landlord_gets_email_and_org_copy_once(db, org, landlord_user, landlord_membership):
    org.landlord_email_alerts = True
    org.notification_email = "info@company.co.ke"
    db.flush()
    outsider = _outsider(db)
    send = FakeSend()

    n = deliver_alert_emails(
        db, [_item(org, landlord_user), _item(org, landlord_user), _item(org, outsider)], send=send
    )

    # Same alert twice in one batch → one email each; outsider (not a landlord) → nothing.
    assert n == 2
    assert send.to == [landlord_user.email.lower(), "info@company.co.ke"]
    subject, content = send.sent[0][1], send.sent[0][2]
    assert subject == "AlphaOne: New ticket #abc12345"
    assert "Leaking tap" in content and "/owner/notifications" in content
    assert "copy" in send.sent[1][2]


def test_alerts_off_only_org_copy(db, org, landlord_user, landlord_membership):
    org.landlord_email_alerts = False
    org.notification_email = "office@company.co.ke"
    db.flush()
    send = FakeSend()

    deliver_alert_emails(db, [_item(org, landlord_user, body="<script>x</script>")], send=send)

    assert send.to == ["office@company.co.ke"]
    assert "<script>" not in send.sent[0][2]  # alert text is escaped


def test_alerts_off_and_no_org_email_sends_nothing(db, org, landlord_user, landlord_membership):
    org.landlord_email_alerts = False
    org.notification_email = None
    db.flush()
    send = FakeSend()
    assert deliver_alert_emails(db, [_item(org, landlord_user)], send=send) == 0
    assert send.sent == []


def test_settings_save_and_clear(db, org, landlord_user, landlord_membership):
    out = update_notification_settings(
        payload=NotificationSettingsUpdate(landlord_email_alerts=False,
                                           notification_email="  Info@Company.CO.KE "),
        current_user=landlord_user, db=db,
    )
    assert out["landlord_email_alerts"] is False
    assert out["notification_email"] == "info@company.co.ke"
    assert out["landlord_email"] == landlord_user.email

    out = update_notification_settings(
        payload=NotificationSettingsUpdate(notification_email=""),
        current_user=landlord_user, db=db,
    )
    assert out["notification_email"] is None
    assert out["landlord_email_alerts"] is False  # untouched

    got = get_notification_settings(current_user=landlord_user, db=db)
    assert got["notification_email"] is None


def test_settings_bad_email_refused(db, org, landlord_user, landlord_membership):
    with pytest.raises(HTTPException) as exc:
        update_notification_settings(
            payload=NotificationSettingsUpdate(notification_email="nope"),
            current_user=landlord_user, db=db,
        )
    assert exc.value.status_code == 400
