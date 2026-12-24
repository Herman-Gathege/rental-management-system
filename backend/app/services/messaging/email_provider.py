#backend/app/services/messaging/email_provider.py
"""
Email (SendGrid) messaging provider.

Mirrors whatsapp_provider.py: implements BaseMessagingProvider so
messaging_service can swap providers by channel. No inbound webhook yet —
D15C implements a real signature check; this stub returns True so the
outbound path works today.
"""
import os

from app.services.email_service import send_email
from app.services.messaging import templates
from app.services.messaging.base_provider import (
    BaseMessagingProvider,
    MessagingProviderError,
)


class EmailProvider(BaseMessagingProvider):
    """Sends messages via SendGrid (REST API)."""

    def __init__(self):
        # Validate configuration early so failures surface at send time.
        if not os.getenv("SENDGRID_API_KEY") or not os.getenv("EMAIL_FROM"):
            raise MessagingProviderError(
                "Email provider not configured. Set SENDGRID_API_KEY and EMAIL_FROM."
            )

    # ─── Template messages ───

    def send_template(
        self,
        to_email: str,
        template_name: str,
        variables: dict,
        language_code: str = "en_US",
    ) -> dict:
        """Render a template's freeform body (variables dict) and send as HTML."""
        try:
            body = templates.render_freeform(template_name, variables)
        except KeyError as exc:
            raise MessagingProviderError(f"Unknown email template: {template_name}") from exc

        if not body:
            raise MessagingProviderError(f"Template '{template_name}' rendered empty")

        ok = send_email(to_email, _template_subject(template_name), body)
        if not ok:
            raise MessagingProviderError(f"SendGrid failed for template '{template_name}'")
        return {"provider_message_id": None, "status": "sent", "raw_response": {}}

    # ─── Free-form text ───

    def send_freeform_text(
        self,
        to_email: str,
        body: str,
        subject: str = "AlphaOne message",
    ) -> dict:
        """Send a raw text body as an email."""
        ok = send_email(to_email, subject, body)
        if not ok:
            raise MessagingProviderError("SendGrid failed for free-form email")
        return {"provider_message_id": None, "status": "sent", "raw_response": {}}

    # ─── Webhook signature verification (Phase 2) ───

    def validate_webhook_signature(self, raw_body: bytes, signature_header: str) -> bool:
        # No inbound email webhook yet (D15C). Stub: accept for now.
        return True


def _template_subject(template_name: str) -> str:
    return f"AlphaOne: {template_name.replace('_', ' ').title()}"