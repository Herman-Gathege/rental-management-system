# backend/app/api/deps.py
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.core.jwt import decode_token
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.core.roles import MONEY_ROLES

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    payload = decode_token(token)

    user_id = payload.get("sub")

    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


def require_money_role(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Dependency that ensures the current user has a money-handling role (LANDLORD or FINANCE)."""
    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == current_user.id)
        .first()
    )
    if not membership:
        raise HTTPException(status_code=403, detail="No organization found")
    role = membership.role.name if membership.role else None
    if role not in MONEY_ROLES:
        raise HTTPException(status_code=403, detail="Access denied: finance or landlord role required")
    return current_user, membership, db

    