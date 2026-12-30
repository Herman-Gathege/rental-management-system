# backend/app/models/organization.py
#
# Dec 2026: landlord email alerts.
#   - landlord_email_alerts: when on (default), every in-app alert a landlord
#     gets is also emailed to their sign-up email.
#   - notification_email: optional extra inbox (e.g. info@company.co.ke) that
#     gets a copy of the landlord's alerts. Empty = no copies.
# See app/services/landlord_email_alerts.py.
import uuid
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Boolean, true
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base

class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)

     # The user who created the organization (landlord)
    owner_id = Column(String, ForeignKey("users.id"), nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    # Dec 2026 — landlord email alerts
    notification_email = Column(String(254), nullable=True)
    landlord_email_alerts = Column(Boolean, nullable=False, default=True, server_default=true())

    # relationships
    owner = relationship("User")
    members = relationship("OrganizationMember", back_populates="organization")
    properties = relationship("Property", back_populates="organization")
