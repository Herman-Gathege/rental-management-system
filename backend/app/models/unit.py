# backend/app/models/unit.py
#
# Dec 2026 (Item 9): unit status + freeze.
#   status    — available | blocked | under_repair (default available)
#   is_frozen — excluded from monthly billing, independent of status
# Blocked, under-repair and frozen units are skipped by the monthly billing
# run (see routes/charges.py generate_monthly_charges).
#
# Dec 2026: status_note — optional reason shown with a blocked / under-repair
# unit (e.g. "Construction until March"). Blocked and under-repair units
# can't take a new tenant (services/unit_availability.py).

import uuid
from sqlalchemy import Column, String, Integer, Float, Numeric, Boolean, DateTime, ForeignKey, text
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base

UNIT_STATUSES = ("available", "blocked", "under_repair")
# Statuses the monthly billing run skips (frozen units are skipped too).
UNBILLED_STATUSES = ("blocked", "under_repair")


class Unit(Base):
    __tablename__ = "units"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    property_id = Column(String, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)  # e.g. "Unit A1", "Room 4B"
    description = Column(String, nullable=True)
    bedrooms = Column(Integer, nullable=True)
    bathrooms = Column(Integer, nullable=True)
    size_sqm = Column(Float, nullable=True)
    rent_amount = Column(Numeric(10, 2), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Item 9
    status = Column(String, nullable=False, default="available", server_default="available")
    is_frozen = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    status_note = Column(String, nullable=True)

    # Relationships
    property = relationship("Property", backref="units")
    leases = relationship("Lease", back_populates="unit")
