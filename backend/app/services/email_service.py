#backend\app\services\email_service.py
"""
Transactional email via Resend.

Public entry point `send_email(to_email, subject, content, html=None) -> bool`
keeps the original signature so existing callers keep working.

Adds bounded retry (2 retries, 1s->2s backoff), structured logging, message-ID
capture, and a backward-compatible `EmailSendResult` returned optionally.
"""
import html as _html
import logging
import os
import time
from dataclasses import dataclass
from typing import Optional

import resend

logger = logging.getLogger(__name__)

BRAND_NAME = "AlphaOne"
BRAND_URL = "https://alphaone.africa"

PERMANENT_ERROR_MARKERS = (
    "validation", "invalid", "unauthorized", "forbidden", "authentication",
    "api key", "not configured", "missing",
)


@dataclass
class EmailSendResult:
    success: bool
    provider_message_id: Optional[str] = None
    error_category: Optional[str] = None
    retryable: bool = True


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
        return _shell(stripped)
    return _shell(_html.escape(content))


def _is_permanent(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(m in msg for m in PERMANENT_ERROR_MARKERS)


def _extract_id(result) -> Optional[str]:
    if isinstance(result, dict):
        return result.get("id")
    return getattr(result, "id", None)


def send_email(to_email: str, subject: str, content: str, html: str = None) -> bool:
    """Send a transactional email via Resend. Sync, with bounded retries."""
    result = send_email_with_result(to_email, subject, content, html)
    return result.success


def send_email_with_result(to_email: str, subject: str, content: str, html: str = None) -> EmailSendResult:
    if not to_email or not isinstance(to_email, str) or "@" not in to_email:
        logger.warning("send_email: invalid recipient; skipping subject=%s", subject)
        return EmailSendResult(success=False, error_category="invalid_recipient", retryable=False)

    if not subject:
        logger.warning("send_email: missing subject; skipping")
        return EmailSendResult(success=False, error_category="invalid_subject", retryable=False)

    if content is None and html is None:
        logger.warning("send_email: missing content; skipping subject=%s", subject)
        return EmailSendResult(success=False, error_category="invalid_content", retryable=False)

    api_key = os.getenv("RESEND_API_KEY")
    if not api_key:
        logger.error("send_email: RESEND_API_KEY not set; subject=%s", subject)
        return EmailSendResult(success=False, error_category="not_configured", retryable=False)

    from_email = os.getenv("EMAIL_FROM")
    if not from_email:
        logger.error("send_email: EMAIL_FROM not set; subject=%s", subject)
        return EmailSendResult(success=False, error_category="not_configured", retryable=False)

    resend.api_key = api_key
    html_content = _to_html(content or "", html)

    last_exc = None
    for attempt in range(3):
        try:
            result = resend.Emails.send({
                "from": from_email,
                "to": [to_email],
                "subject": subject,
                "html": html_content,
            })
            msg_id = _extract_id(result)
            if msg_id:
                logger.info("send_email: sent id=%s subject=%s", msg_id, subject)
            else:
                logger.info("send_email: sent (no id) subject=%s", subject)
            return EmailSendResult(success=True, provider_message_id=msg_id, retryable=False)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            permanent = _is_permanent(exc)
            logger.error(
                "send_email: attempt %d failed subject=%s permanent=%s",
                attempt + 1, subject, permanent,
            )
            if permanent:
                return EmailSendResult(success=False, error_category="permanent", retryable=False)
            if attempt < 2:
                time.sleep(1 * (attempt + 1))

    return EmailSendResult(success=False, error_category="transient", retryable=True)


def _send_email_sync(to_email: str, subject: str, content: str, html: str = None) -> None:
    send_email(to_email, subject, content, html)


def send_email_async(bg_tasks, to_email: str, subject: str, content: str, html: str = None) -> None:
    bg_tasks.add_task(_send_email_sync, to_email, subject, content, html)
