#backend/app/services/messaging/messaging_service.py
"""
Messaging service.

The ONE place the rest of the codebase calls when it wants to send a message.
Handles:
  - Choosing the provider by channel (default: email via SendGrid; WhatsApp
    still available for historical/optional sending)
  - Rendering templates (free-form OR Meta-template depending on env flag)
  - Persisting the message to the database
  - Catching and logging provider errors

Example usage from any route:

    from app.services.messaging import send_notification

    send_notification(
        db=db,
        organization_id=org.id,
        phone_number=tenant.email,          # email address when channel="email"
        template_name="payment_receipt",
        variables={...},
        triggered_by_user_id=current_user.id,
        tenant_id=tenant.id,
    )
"""
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.message import Message
from app.services.messaging.whatsapp_provider import WhatsAppProvider
from app.services.messaging.email_provider import EmailProvider
from app.services.messaging.base_provider import MessagingProviderError
from app.services.messaging import templates


# ─── Helpers ───

def _get_provider(channel: str = "email"):
    """Return the provider for the given channel (default: email)."""
    if channel == "whatsapp":
        return WhatsAppProvider()
    return EmailProvider()


def _use_meta_templates() -> bool:
    """Whether to send via Meta-approved templates or as free-form text."""
    return settings.whatsapp.use_templates


def _email_subject(template_name: str) -> str:
    return f"AlphaOne: {template_name.replace('_', ' ').title()}"


# ─── Public API ───

def send_notification(
    db: Session,
    organization_id: str,
    phone_number: str,
    template_name: str,
    variables: dict,
    triggered_by_user_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    message_type: str = "notification",
    channel: str = "email",
) -> Message:
    """
    Send a notification using a registered template.

    Args:
        db: SQLAlchemy session — caller is responsible for commit
        organization_id: Which org this message belongs to
        phone_number: Recipient (phone for whatsapp channel, email for email channel)
        template_name: Key from templates.TEMPLATES
        variables: Dict of values to fill into the template
        triggered_by_user_id: Optional FK to user who triggered the send
        tenant_id: Optional FK to tenant the message is about
        message_type: Category — defaults to "notification"
        channel: "email" (default) or "whatsapp"

    Returns:
        The persisted Message row (status will be "sent" or "failed")
    """
    # Render the body text — both for storing AND for free-form sends
    body = templates.render_freeform(template_name, variables)

    # Create the Message row in 'queued' state — we save first so we have
    # an audit trail even if the provider call fails
    message = Message(
        id=str(uuid.uuid4()),
        organization_id=organization_id,
        phone_number=phone_number,
        direction="outgoing",
        message_type=message_type,
        content=body,
        template_name=template_name,
        status="queued",
        channel=channel,
        triggered_by_user_id=triggered_by_user_id,
        tenant_id=tenant_id,
    )
    db.add(message)
    db.flush()

    # Make the actual provider call
    try:
        provider = _get_provider(channel)

        if channel == "email":
            # Email sends the rendered body as HTML via SendGrid.
            result = provider.send_freeform_text(phone_number, body, subject=_email_subject(template_name))
        elif settings.whatsapp.use_templates:
            # Production WhatsApp mode — use Meta-approved template
            params = templates.get_template_params(template_name, variables)
            lang = templates.get_template_language(template_name)
            result = provider.send_template(
                phone_number,
                template_name,
                params,
                lang,
            )
        else:
            # Dev WhatsApp mode — send free-form text
            result = provider.send_freeform_text(phone_number, body)

        message.status = "sent"
        message.provider_message_id = result.get("provider_message_id")

    except MessagingProviderError as e:
        message.status = "failed"
        message.error_message = str(e)

    # Do NOT commit here — let the caller commit when they're ready,
    # alongside their other changes. This keeps the messaging service
    # composable with other DB operations.
    db.flush()

    return message


def send_template_message(
    db: Session,
    organization_id: str,
    phone_number: str,
    template_name: str,
    variables: dict,
    channel: str = "email",
    **kwargs,
) -> Message:
    """Alias for send_notification with explicit "template" semantic."""
    return send_notification(
        db=db,
        organization_id=organization_id,
        phone_number=phone_number,
        template_name=template_name,
        variables=variables,
        channel=channel,
        **kwargs,
    )


def send_freeform_message(
    db: Session,
    organization_id: str,
    phone_number: str,
    body: str,
    triggered_by_user_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    message_type: str = "reply",
    channel: str = "email",
) -> Message:
    """
    Send a raw text message — no template.

    Defaults to the email channel. Use WhatsApp explicitly by passing
    channel="whatsapp".
    """
    message = Message(
        id=str(uuid.uuid4()),
        organization_id=organization_id,
        phone_number=phone_number,
        direction="outgoing",
        message_type=message_type,
        content=body,
        status="queued",
        channel=channel,
        triggered_by_user_id=triggered_by_user_id,
        tenant_id=tenant_id,
    )
    db.add(message)
    db.flush()

    try:
        provider = _get_provider(channel)
        result = provider.send_freeform_text(phone_number, body)
        message.status = "sent"
        message.provider_message_id = result.get("provider_message_id")
    except MessagingProviderError as e:
        message.status = "failed"
        message.error_message = str(e)

    db.flush()
    return message