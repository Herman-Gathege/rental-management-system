# backend/app/services/landlord_email_alerts.py
"""
Landlord email alerts — Dec 2026.

Every in-app notification (the bell) that goes to a LANDLORD is also emailed:
  1. to the landlord's own sign-up email, when the organization's
     `landlord_email_alerts` switch is on (default: on), and
  2. as a copy to the organization's optional `notification_email`
     (e.g. info@company.co.ke), when one is set.

Nothing else changes: same sender (EMAIL_FROM via Resend), and property
managers, finance users and tenants get exactly what they got before.

How it hooks in without touching existing code
──────────────────────────────────────────────
In-app alerts are Notification rows. Instead of editing every place that
creates one, this module listens to SQLAlchemy session events:
  - after_flush:  remember each new Notification row (ids + text only)
  - after_commit: hand the remembered rows to a small background worker
  - after_rollback: forget them (a rolled-back alert was never shown, so it
    must not be emailed either)
So a new kind of landlord alert added later is emailed automatically.

The worker opens its own DB session, decides who is a landlord, and sends.
Failures are logged and never raised — an email problem can never break the
action that created the alert, and the bell is unaffected.

Set LANDLORD_EMAIL_ALERTS_ENABLED=false to switch all of this off.
"""
from __future__ import annotations

import html
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterable, Optional

from sqlalchemy import event, func
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_PENDING_KEY = "_landlord_alert_emails"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_EMAIL_LEN = 254
APP_URL = "https://alphaone.africa"

_executor: Optional[ThreadPoolExecutor] = None


# ─── Small helpers (also used by the settings route) ──────────────────────

def clean_notification_email(value: Optional[str]) -> Optional[str]:
    """Trim + lowercase. Empty → None. Raises ValueError when not an email."""
    v = (value or "").strip().lower()
    if not v:
        return None
    if len(v) > MAX_EMAIL_LEN or not _EMAIL_RE.match(v):
        raise ValueError("Enter a valid email address, e.g. info@yourcompany.co.ke")
    return v


def _enabled() -> bool:
    return os.getenv("LANDLORD_EMAIL_ALERTS_ENABLED", "true").strip().lower() not in ("0", "false", "no", "off")


def _is_landlord(db: Session, user_id: str, org_id: str) -> bool:
    from app.models.organization_member import OrganizationMember
    from app.models.role import Role

    return (
        db.query(OrganizationMember.user_id)
        .join(Role, Role.id == OrganizationMember.role_id)
        .filter(
            OrganizationMember.user_id == user_id,
            OrganizationMember.organization_id == org_id,
            func.upper(Role.name) == "LANDLORD",
        )
        .first()
        is not None
    )


def _render(org_name: str, title: str, body: str, *, copy_note: bool) -> tuple[str, str]:
    """Return (subject, html_content). Content starts with '<' so
    email_service wraps it in the standard AlphaOne shell."""
    t = html.escape(title or "New alert")
    b = html.escape(body or "")
    o = html.escape(org_name or "your organization")
    link = f"{APP_URL}/owner/notifications"

    if copy_note:
        footer = (
            f"You're getting this copy because this address is the notification email for {o}. "
            "The landlord can change it in Settings → Notifications."
        )
    else:
        footer = (
            f"You're getting this because email alerts are on for {o}. "
            "You can turn them off in Settings → Notifications."
        )

    content = (
        f"<p style=\"margin:0 0 4px;color:#6b7280;font-size:13px;\">{o}</p>"
        f"<h2 style=\"margin:0 0 12px;font-size:18px;\">{t}</h2>"
        + (f"<p style=\"margin:0 0 20px;\">{b}</p>" if b else "")
        + f"<p style=\"margin:0 0 24px;\"><a href=\"{link}\" "
        "style=\"display:inline-block;background:#0f172a;color:#fff;text-decoration:none;"
        "padding:10px 18px;border-radius:6px;font-weight:600;\">Open in AlphaOne</a></p>"
        f"<p style=\"margin:0;color:#6b7280;font-size:12px;\">{footer}</p>"
    )
    return f"AlphaOne: {title or 'New alert'}", content


# ─── Delivery (testable: pass a db session and a fake sender) ─────────────

def deliver_alert_emails(
    db: Session,
    items: Iterable[dict],
    send: Optional[Callable[[str, str, str], bool]] = None,
) -> int:
    """Email the landlord alerts in `items`. Returns how many emails were sent.

    Each item: {organization_id, user_id, title, body, notification_type}.
    Items for non-landlords are skipped. The organization copy is sent once
    per alert even when the same alert went to several landlords.
    """
    from app.models.organization import Organization
    from app.models.users import User

    if send is None:
        from app.services.email_service import send_email as send

    sent = 0
    # (org_id, type, title, body) -> addresses already emailed for that alert
    delivered: dict[tuple, set] = {}

    for it in items:
        try:
            org = db.query(Organization).filter(Organization.id == it["organization_id"]).first()
            user = db.query(User).filter(User.id == it["user_id"]).first()
            if not org or not user or not _is_landlord(db, user.id, org.id):
                continue

            key = (org.id, it.get("notification_type"), it.get("title"), it.get("body"))
            done = delivered.setdefault(key, set())

            own = (user.email or "").strip().lower()
            if getattr(org, "landlord_email_alerts", True) and own and own not in done:
                subject, content = _render(org.name, it.get("title"), it.get("body"), copy_note=False)
                if send(own, subject, content):
                    sent += 1
                done.add(own)

            extra = (getattr(org, "notification_email", None) or "").strip().lower()
            if extra and extra not in done:
                subject, content = _render(org.name, it.get("title"), it.get("body"), copy_note=True)
                if send(extra, subject, content):
                    sent += 1
                done.add(extra)
        except Exception as exc:  # noqa: BLE001 — never break on one bad item
            logger.exception("landlord alert email failed for %s: %s", it, exc)
    return sent


def _deliver_in_background(items: list[dict]) -> None:
    if not os.getenv("RESEND_API_KEY") or not os.getenv("EMAIL_FROM"):
        logger.debug("landlord alert emails skipped: email not configured")
        return
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        deliver_alert_emails(db, items)
    except Exception as exc:  # noqa: BLE001
        logger.exception("landlord alert email worker failed: %s", exc)
    finally:
        db.close()


# ─── Session hooks ─────────────────────────────────────────────────────────

def _after_flush(session: Session, flush_context) -> None:
    from app.models.notification import Notification

    for obj in session.new:
        if isinstance(obj, Notification):
            session.info.setdefault(_PENDING_KEY, []).append({
                "organization_id": obj.organization_id,
                "user_id": obj.user_id,
                "title": obj.title,
                "body": obj.body,
                "notification_type": obj.notification_type,
            })


def _after_commit(session: Session) -> None:
    items = session.info.pop(_PENDING_KEY, None)
    if not items or not _enabled():
        return
    global _executor
    try:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="landlord-alerts")
        _executor.submit(_deliver_in_background, items)
    except Exception as exc:  # noqa: BLE001
        logger.exception("could not queue landlord alert emails: %s", exc)


def _after_rollback(session: Session) -> None:
    session.info.pop(_PENDING_KEY, None)


def install() -> None:
    """Register the session hooks once (safe to call repeatedly)."""
    if not event.contains(Session, "after_flush", _after_flush):
        event.listen(Session, "after_flush", _after_flush)
        event.listen(Session, "after_commit", _after_commit)
        event.listen(Session, "after_rollback", _after_rollback)


install()
