"""Seed a test landlord + org for local dev testing. Run from container:
    docker exec -it rental_backend python /app/scripts/seed_test_landlord.py
"""
import sys
import uuid
from datetime import datetime

sys.path.insert(0, "/app")

from app.db.session import SessionLocal
from app.core.security import hash_password
from app.core.roles import LANDLORD
from app.models.users import User
from app.models.organization import Organization
from app.models.organization_member import OrganizationMember
from app.models.role import Role

EMAIL = "test@local.dev"
PASSWORD = "Testpass123!"
FULL_NAME = "Test Landlord"
PHONE = "+254700000000"
ORG_NAME = "Test Org"

db = SessionLocal()
try:
    if db.query(User).filter(User.email == EMAIL).first():
        print(f"User {EMAIL} already exists. Skipping.")
        sys.exit(0)

    role = db.query(Role).filter(Role.name == LANDLORD).first()
    if not role:
        print(f"Role '{LANDLORD}' not found. Run seed_roles first.")
        sys.exit(1)

    # Create the user first and flush so the ID is available for org.owner_id.
    user = User(
        id=str(uuid.uuid4()),
        email=EMAIL,
        full_name=FULL_NAME,
        password_hash=hash_password(PASSWORD),
        is_active=True,
        phone=PHONE,
        phone_verified=True,
        role_id=role.id,
        failed_login_count=0,
    )
    db.add(user)
    db.flush()

    org = Organization(
        id=str(uuid.uuid4()),
        name=ORG_NAME,
        owner_id=user.id,
    )
    db.add(org)
    db.flush()

    membership = OrganizationMember(
        id=str(uuid.uuid4()),
        user_id=user.id,
        organization_id=org.id,
        role_id=role.id,
    )
    db.add(membership)

    db.commit()
    print(f"Created landlord: {EMAIL} / {PASSWORD}")
    print(f"Organization: {ORG_NAME}")
except Exception as e:
    db.rollback()
    print(f"Error: {e}")
    sys.exit(1)
finally:
    db.close()
