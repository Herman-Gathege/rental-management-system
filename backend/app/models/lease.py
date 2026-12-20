#backend\app\models\lease.py

import uuid
from sqlalchemy import Column, String, Date, Numeric, Integer, DateTime, ForeignKey, JSON
from sqlalchemy.ext.mutable import MutableList
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base


class Lease(Base):
    __tablename__ = "leases"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id = Column(String, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)

    unit_id = Column(String, ForeignKey("units.id"), nullable=False)
    tenant_id = Column(String, ForeignKey("tenants.id"), nullable=False)

    # ─── Term ───
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)

    # Possession / handover date — may differ from start_date
    # if keys are issued later (e.g. after rent + deposit are paid)
    move_in_date = Column(Date, nullable=True)

    # ─── Financial ───
    rent_amount = Column(Numeric(12, 2), nullable=False)
    deposit_amount = Column(Numeric(12, 2), nullable=True, default=0)
    billing_day = Column(Integer, default=1)

    # ─── Optional deposits (Bundle 3) ───
    # Blank (NULL) means not charged. Each filled amount has its own deposit
    # charge (charge_type "deposit", deposit_kind water/garbage/...).
    # Water is worked out as rate x basis; both inputs are kept so the amount
    # can be explained later.
    water_deposit = Column(Numeric(12, 2), nullable=True)
    water_deposit_rate = Column(Numeric(12, 2), nullable=True)
    water_deposit_basis = Column(Numeric(12, 2), nullable=True)
    garbage_deposit = Column(Numeric(12, 2), nullable=True)
    electricity_deposit = Column(Numeric(12, 2), nullable=True)
    service_charge_deposit = Column(Numeric(12, 2), nullable=True)

    # ─── Utility billing fields (D14.3) ───
    # Blank (NULL) means not charged for that utility.
    water_per_unit_rate = Column(Numeric(12, 2), nullable=True)
    water_previous_reading = Column(Numeric(12, 2), nullable=True)
    water_current_reading = Column(Numeric(12, 2), nullable=True)
    water_last_read_at = Column(Date, nullable=True)
    garbage_monthly = Column(Numeric(12, 2), nullable=True)
    electricity_monthly = Column(Numeric(12, 2), nullable=True)
    service_charge_monthly = Column(Numeric(12, 2), nullable=True)

    # ─── Signing details ───
    # If the lease is signed by someone acting on behalf of the actual landlord
    # (e.g. "Adam Sirali signing for Erick Sirali"), this records that
    signed_on_behalf_of = Column(String, nullable=True)

    # URL to the scanned signed lease document (uploaded after signing)
    # signed_lease_url = Column(String, nullable=True)
    # URLs to scanned signed lease documents
    signed_lease_urls = Column(
        MutableList.as_mutable(JSON),
        nullable=True,
        default=list
    )

    custom_fields = Column(
        MutableList.as_mutable(JSON),
        nullable=True,
        default=list
    )
    # ─── Status ───
    # active / ended / terminated / pending_inspection / transferred
    # "transferred" (Bundle 2): the tenant moved to another unit. The tenancy
    # continues on the lease that points back here via transferred_from_lease_id.
    status = Column(String, default="active")

    # ─── Transfer link (Bundle 2) ───
    # Set on the NEW lease when a tenant is transferred between units. Leases
    # linked this way form one tenancy chain: billing_service settles rent and
    # deposit across the whole chain, so the tenant keeps one balance and one
    # deposit while each unit keeps its own lease history.
    transferred_from_lease_id = Column(
        String,
        ForeignKey("leases.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    organization = relationship("Organization")
    unit = relationship("Unit")
    tenant = relationship("Tenant", back_populates="leases")
    charges = relationship("Charge", back_populates="lease", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="lease", cascade="all, delete-orphan")
    inspections = relationship("LeaseInspection", back_populates="lease", cascade="all, delete-orphan")
