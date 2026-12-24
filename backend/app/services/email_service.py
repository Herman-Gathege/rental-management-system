#backend/app/services/email_service.py
"""
Transactional email via SendGrid.

Public entry point is `send_email(to_email, subject, content)` which keeps
the original 3-arg signature so existing callers (forgot-password, the
account-locked email fallback) keep working. Content that starts with "<"
is treated as a caller-supplied HTML fragment and wrapped in the AlphaOne
shell; plain text is escaped and wrapped. Pass `html=` to send full HTML.

Adds bounded retry (2 retries, 1s→2s backoff) and structured logging.
"""
import html as _html
import logging
import os
import time

from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

logger = logging.getLogger(__name__)

BRAND_NAME = "AlphaOne"
BRAND_URL = "https://alphaone.africa"


def _shell(body_html: str) -> str:
    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        "<title>%s</title></head>"
        "<body style=\"margin:0;padding:0;background:#f5f6f8;"
        "font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;\">"
        "<div style=\"max-width:600px;margin:0 auto;padding:24px;\">"
        "<div style=\"background:#0f172a;color:#fff;padding:20px 24px;"
        "border-radius:8px 8px 0 0;\"><strong style=\"font-size:18px;\">%s</strong></div>"
        "<div style=\"background:#fff;padding:24px;border:1px solid #e5e7eb;"
        "border-top:none;border-radius:0 0 8px 8px;color:#111827;"
        "font-size:15px;line-height:1.5;\">%s</div>"
        "<div style=\"padding:16px 4px;color:#6b7280;font-size:12px;"
        "text-align:center;\">%s &middot; %s</div>"
        "</div></body></html>"
    ) % (BRAND_NAME, BRAND_NAME, body_html, BRAND_NAME, BRAND_URL)


def _to_html(content: str, html: str = None) -> str:
    if html is not None:
        return html
    stripped = content.lstrip()
    if stripped.startswith("<"):
        # Caller supplied an HTML fragment — trust it, wrap in the shell.
        return _shell(stripped)
    # Plain text — escape so it renders as text inside the branded shell.
    return _shell(_html.escape(content))


def send_email(to_email: str, subject: str, content: str, html: str = None) -> bool:
    """Send a transactional email via SendGrid. Sync, with retries."""
    if not to_email:
        logger.warning("send_email: missing recipient; skipping subject=%s", subject)
        return False

    api_key = os.getenv("SENDGRID_API_KEY")
    if not api_key:
        logger.error("send_email: SENDGRID_API_KEY not set; subject=%s", subject)
        return False

    message = Mail(
        from_email=os.getenv("EMAIL_FROM"),
        to_emails=to_email,
        subject=subject,
        html_content=_to_html(content, html),
    )

    # 1 attempt + 2 retries with backoff.
    for attempt in range(3):
        try:
            sg = SendGridAPIClient(api_key)
            response = sg.send(message)
            if 200 <= response.status_code < 300:
                return True
            logger.error(
                "send_email: SendGrid status %s subject=%s", response.status_code, subject
            )
        except Exception as exc:  # noqa: BLE001 — best-effort transactional email
            logger.error(
                "send_email: attempt %d failed subject=%s err=%s",
                attempt + 1, subject, exc,
            )
        if attempt < 2:
            time.sleep(1 * (attempt + 1))  # 1s, then 2s backoff

    return False


def _send_email_sync(to_email: str, subject: str, content: str, html: str = None) -> None:
    send_email(to_email, subject, content, html)


def send_email_async(bg_tasks, to_email: str, subject: str, content: str, html: str = None) -> None:
    """Fire-and-forget variant for high-volume callers (queued background task)."""
    bg_tasks.add_task(_send_email_sync, to_email, subject, content, html)