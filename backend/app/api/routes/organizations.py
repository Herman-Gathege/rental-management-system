#backend\app\api\routes\organizations.py
#
# Dec 2026: GET/PUT /organizations/notification-settings — the landlord turns
# their alert emails on/off and sets an optional organization notification
# email. Importing landlord_email_alerts also switches on the email hook
# (see app/services/landlord_email_alerts.py).

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.orm import Session
import uuid

from app.db.deps import get_db
from app.api.deps import get_current_user
from app.api.routes.auth import _derive_name_from_email
from app.models.users import User
from app.models.role import Role
from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.organization_invitation import OrganizationInvitation
from app.schemas.organization import InviteRequest, InvitationOut, NotificationSettingsUpdate
from app.schemas.auth import RegisterInviteSchema
from app.core.roles import LANDLORD, ALL_ROLES, TENANT
from app.core.password_policy import validate_password
from app.services.messaging import notify_org_invite
from app.services.tenant_linking import link_tenant_to_user
from app.services import password_history_service
from app.services import audit_service
from app.core.security import hash_password
from app.core.jwt import create_access_token
from app.services.landlord_email_alerts import clean_notification_email


router = APIRouter(prefix="/organizations", tags=["Organizations"])


# ─── Get My Organization ───

@router.get("/me")
def get_my_organization(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == current_user.id)
        .first()
    )

    if not membership:
        raise HTTPException(status_code=404, detail="User has no organization")

    org = db.query(Organization).filter(
        Organization.id == membership.organization_id
    ).first()

    members = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.organization_id == org.id)
        .all()
    )

    return {
        "organization": {
            "id": org.id,
            "name": org.name,
            "created_at": org.created_at
        },
        "members": [
            {
                "user_id": m.user.id,
                "email": m.user.email,
                "name": m.user.email.split("@")[0],
                "role": m.role.name
            }
            for m in members
        ],
        "my_role": membership.role.name
    }


# ─── Notification settings (Dec 2026 — landlord email alerts) ───

def _landlord_org(db: Session, current_user: User) -> Organization:
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == current_user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="You do not belong to any organization")
    if not membership.role or membership.role.name.upper() != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can change notification settings")
    org = db.query(Organization).filter(Organization.id == membership.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


def _notification_settings_payload(org: Organization, current_user: User) -> dict:
    return {
        "organization_name": org.name,
        "landlord_email": current_user.email,
        "landlord_email_alerts": bool(
            org.landlord_email_alerts if org.landlord_email_alerts is not None else True
        ),
        "notification_email": org.notification_email,
    }


@router.get("/notification-settings")
def get_notification_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _landlord_org(db, current_user)
    return _notification_settings_payload(org, current_user)


@router.put("/notification-settings")
def update_notification_settings(
    payload: NotificationSettingsUpdate,
    request: Request = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _landlord_org(db, current_user)

    old_values = {
        "landlord_email_alerts": org.landlord_email_alerts,
        "notification_email": org.notification_email,
    }

    if payload.notification_email is not None:
        try:
            org.notification_email = clean_notification_email(payload.notification_email)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    if payload.landlord_email_alerts is not None:
        org.landlord_email_alerts = bool(payload.landlord_email_alerts)

    audit_service.log_action(
        db=db,
        organization_id=org.id,
        user_id=current_user.id,
        action="update",
        entity_type="organization",
        entity_id=org.id,
        description="Updated notification settings",
        old_values=old_values,
        new_values={
            "landlord_email_alerts": org.landlord_email_alerts,
            "notification_email": org.notification_email,
        },
        ip_address=audit_service.get_client_ip(request) if request is not None else None,
    )

    db.commit()
    db.refresh(org)
    return _notification_settings_payload(org, current_user)


# ─── Invite User to Organization ───


@router.post("/invite")
def invite_user(
    invite: InviteRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # 1. Verify current user is a LANDLORD in their org
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == current_user.id)
        .first()
    )

    if not membership:
        raise HTTPException(status_code=403, detail="You do not belong to any organization")

    if membership.role.name != LANDLORD:
        raise HTTPException(status_code=403, detail="Only landlords can invite users")

    org_id = membership.organization_id

    # 2. Validate the role
    if invite.role not in ALL_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {ALL_ROLES}")

    if invite.role == LANDLORD:
        raise HTTPException(status_code=400, detail="Cannot invite another landlord")

    # 3. Check if user is already a member
    existing_user = db.query(User).filter(User.email == invite.email).first()
    if existing_user:
        existing_membership = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.user_id == existing_user.id,
                OrganizationMember.organization_id == org_id
            )
            .first()
        )
        if existing_membership:
            raise HTTPException(status_code=400, detail="User is already a member of this organization")

    # 4. Check for pending invitation
    pending = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.email == invite.email,
            OrganizationInvitation.organization_id == org_id,
            OrganizationInvitation.status == "pending"
        )
        .first()
    )
    if pending:
        raise HTTPException(status_code=400, detail="An invitation is already pending for this email")

    # 5. Get the role
    role = db.query(Role).filter(Role.name == invite.role).first()
    if not role:
        raise HTTPException(status_code=500, detail="Role not found")

    # 6. Create invitation
    invitation = OrganizationInvitation(
        id=str(uuid.uuid4()),
        email=invite.email,
        phone=invite.phone,                  # Phase 3 — optional WhatsApp delivery
        role_id=role.id,
        organization_id=org_id,
        token=str(uuid.uuid4()),
        status="pending"
    )
    db.add(invitation)
    db.flush()

    # Sprint 7 follow-up: audit the invitation creation.
    audit_service.log_action(
        db=db,
        organization_id=org_id,
        user_id=current_user.id,
        action="invite",
        entity_type="invitation",
        entity_id=invitation.id,
        description=f"Invited {invite.email} as {invite.role}",
        new_values={
            "email": invite.email,
            "role": invite.role,
            "phone_provided": bool(invite.phone),
        },
        ip_address=audit_service.get_client_ip(request),
    )

    db.commit()

    # Fire the invite notification (best-effort, background). Email is the
    # primary channel; WhatsApp is used only when no email is available.
    background_tasks.add_task(
        notify_org_invite,
        invitation.id,
        phone=invite.phone,
        email=invite.email,
    )

    return {
        "message": f"Invitation sent to {invite.email}",
        "invitation_id": invitation.id,
        "token": invitation.token,
        "email_queued": True,
        "whatsapp_queued": bool(invite.phone),
    }


# ─── Look Up Invitation By Token (public — Sprint 7 cleanup) ───
#
# Returns non-sensitive display fields for an invitation identified by its
# token. Used by the frontend RegisterInvite page so the invitee sees which
# organization / role they're accepting, and so the password strength gauge
# can run the "doesn't contain your email" check against their real email
# (which the frontend otherwise doesn't have — the email is only known
# server-side, keyed by token).
#
# Public (no auth) because the invited user hasn't got an account yet — the
# token itself is the credential. Anyone holding the token can already POST
# to /accept-invite/{token} or /register-invite/{token}, so exposing the
# email / role / org name they'd be accepting doesn't leak anything new.
# Only pending invitations are visible; accepted / expired ones 404.

@router.get("/invitations/by-token/{token}")
def get_invitation_by_token(
    token: str,
    db: Session = Depends(get_db),
):
    invitation = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.token == token,
            OrganizationInvitation.status == "pending",
        )
        .first()
    )
    if not invitation:
        raise HTTPException(
            status_code=404,
            detail="Invalid or expired invitation",
        )

    org = (
        db.query(Organization)
        .filter(Organization.id == invitation.organization_id)
        .first()
    )

    return {
        "email": invitation.email,
        "role": invitation.role.name if invitation.role else None,
        "organization_name": org.name if org else None,
    }


# ─── Accept Invitation ───

@router.post("/accept-invite/{token}")
def accept_invitation(
    token: str,
    request: Request,
    db: Session = Depends(get_db)
):
    invitation = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.token == token,
            OrganizationInvitation.status == "pending"
        )
        .first()
    )

    if not invitation:
        raise HTTPException(status_code=404, detail="Invalid or expired invitation")

    # Check if user exists
    user = db.query(User).filter(User.email == invitation.email).first()
    if not user:
        return {
            "requires_registration": True,
            "redirect": f"/register-invite/{token}"
        }

    # Check if already a member
    existing = (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.user_id == user.id,
            OrganizationMember.organization_id == invitation.organization_id
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="User is already a member")

    # Create membership
    member = OrganizationMember(
        user_id=user.id,
        organization_id=invitation.organization_id,
        role_id=invitation.role_id,
    )
    db.add(member)

    # ─── Sprint 4.5: link the tenant record to this login ───
    # If this invite is for a TENANT, connect the matching Tenant row
    # (same org + same email, not already linked) so the tenant dashboard
    # can resolve their lease / charges / payments. Email is matched
    # case-insensitively + trimmed inside the helper, so casing/whitespace
    # can't silently break linking. Best-effort: skipped if no tenant matches.
    if invitation.role and invitation.role.name == TENANT:
        link_tenant_to_user(
            db,
            organization_id=invitation.organization_id,
            email=invitation.email,
            user_id=user.id,
        )

    # Mark invitation as accepted
    invitation.status = "accepted"

    # Sprint 7 follow-up: audit the existing user joining the organization.
    # The actor is the user themselves (they clicked the accept link) — this
    # endpoint has no logged-in `current_user` so we attribute self-service.
    audit_service.log_action(
        db=db,
        organization_id=invitation.organization_id,
        user_id=user.id,
        action="create",
        entity_type="membership",
        entity_id=user.id,
        description=f"{invitation.email} joined organization as {invitation.role.name}",
        new_values={
            "email": invitation.email,
            "role": invitation.role.name,
        },
        ip_address=audit_service.get_client_ip(request),
    )

    db.commit()

    org = db.query(Organization).filter(Organization.id == invitation.organization_id).first()

    return {
        "message": f"Welcome to {org.name}!",
        "organization_id": org.id,
        "role": invitation.role.name
    }


@router.post("/register-invite/{token}")
def register_invited_user(
    token: str,
    payload: RegisterInviteSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    # 1. Validate invitation
    invitation = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.token == token,
            OrganizationInvitation.status == "pending"
        )
        .first()
    )

    if not invitation:
        raise HTTPException(
            status_code=404,
            detail="Invalid or expired invitation"
        )

    # 2. Ensure user does NOT already exist
    existing_user = (
        db.query(User)
        .filter(User.email == invitation.email)
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="User already exists"
        )

    # ─── Sprint 7 MVP-1: enforce password policy on invited signups ───
    # Same rules as /auth/register and password reset: min 10 chars,
    # 3-of-4 character classes, blocklist, no overlap with the email.
    # Passing invitation.email lets the policy reject passwords that
    # contain the local-part of the email (e.g. "annewaithaka2026").
    validate_password(payload.password, email=invitation.email)

    # 3. Create user (FIXED PASSWORD BUG)
    user = User(
        email=invitation.email,
        password_hash=hash_password(payload.password),  # IMPORTANT FIX
        is_active=True,
        role_id=invitation.role_id
    )

    db.add(user)
    db.flush()  # ensures user.id is available

    if not user.full_name:
        user.full_name = _derive_name_from_email(user.email)

    # Sprint 7 follow-up: record this initial password to the history table.
    # First-time set → nothing to check against, but this seeds the history
    # so future change/reset can reject reuse.
    password_history_service.record(db, user.id, user.password_hash)

    # 4. Create organization membership
    membership = OrganizationMember(
        user_id=user.id,
        organization_id=invitation.organization_id,
        role_id=invitation.role_id
    )

    db.add(membership)

    # ─── Sprint 4.5: link the tenant record to this new login ───
    # New tenant accounts are created here (WhatsApp invite -> register).
    # Connect the matching Tenant row (same org + same email, not already
    # linked) so the dashboard resolves their data. Email is matched
    # case-insensitively + trimmed inside the helper. user.id is available
    # because db.flush() was already called above.
    if invitation.role and invitation.role.name == TENANT:
        link_tenant_to_user(
            db,
            organization_id=invitation.organization_id,
            email=invitation.email,
            user_id=user.id,
        )

    # 5. Mark invitation as accepted
    invitation.status = "accepted"

    # Sprint 7 follow-up: audit user creation via invite. This was the
    # biggest gap — accounts created through the invite flow (as opposed
    # to /auth/register) previously left no user_created row in audit_logs.
    audit_service.log_action(
        db=db,
        organization_id=invitation.organization_id,
        user_id=user.id,
        action="create",
        entity_type="user",
        entity_id=user.id,
        description=f"New account registered via invite: {invitation.email}",
        new_values={
            "email": invitation.email,
            "role": invitation.role.name,
        },
        ip_address=audit_service.get_client_ip(request),
    )

    db.commit()

    # 6. Create JWT
    access_token = create_access_token({
        "sub": user.id
    })

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": invitation.role.name,
        "organization_id": invitation.organization_id
    }


# ─── List Pending Invitations ───

@router.get("/invitations")
def list_invitations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == current_user.id)
        .first()
    )

    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")

    invitations = (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.organization_id == membership.organization_id)
        .all()
    )

    return [
        {
            "id": inv.id,
            "email": inv.email,
            "role": inv.role.name,
            "status": inv.status,
            "created_at": inv.created_at
        }
        for inv in invitations
    ]
