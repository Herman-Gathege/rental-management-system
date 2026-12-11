# backend/app/models/property.py
from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base


class Property(Base):
    __tablename__ = "properties"

    id = Column(String, primary_key=True, index=True)

    name = Column(String, nullable=False)
    address = Column(String, nullable=False)
    city = Column(String, nullable=False)
    country = Column(String, nullable=False)

    organization_id = Column(String, ForeignKey("organizations.id", ondelete="CASCADE"))

    # ─── Optional deposits offered on this property's leases (Bundle 3) ───
    # All off by default. When a switch is off, the matching field is not
    # offered on the lease form and the backend refuses a value for it on
    # new leases.
    offers_water_deposit = Column(Boolean, nullable=False, default=False, server_default="false")
    offers_garbage_deposit = Column(Boolean, nullable=False, default=False, server_default="false")
    offers_electricity_deposit = Column(Boolean, nullable=False, default=False, server_default="false")
    offers_service_charge_deposit = Column(Boolean, nullable=False, default=False, server_default="false")

    created_at = Column(DateTime, default=datetime.utcnow)

    organization = relationship("Organization")
