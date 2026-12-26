# backend/app/schemas/dashboard.py
"""
Response schemas for the role-based dashboard endpoints (Sprint 4.5).

These are intentionally thin. The dashboard service returns plain dicts of
already-computed values, and FastAPI coerces those dicts into these models for
the response -- so we never hand an ORM object to Pydantic and never need
orm_mode / from_attributes here. Keeping the fields scalar also means they
behave identically under Pydantic v1 and v2.
"""
from typing import Optional
from pydantic import BaseModel


class ManagerSummaryResponse(BaseModel):
    properties: int
    units: int
    occupied_units: int
    vacant_units: int
    tenants: int
    active_leases: int


class FinanceSummaryResponse(BaseModel):
    total_collected: float
    expected_rent: float
    outstanding_balance: float
    overdue_charges: int
    # Sprint 7 cleanup: deposits reported as two separate figures.
    # - deposits_expected  = sum of active-lease deposit_amount (obligation)
    # - deposits_collected = deposit-typed payments on active leases (received)
    # Default 0 so an older backend that only returns the legacy `deposits_held`
    # field still validates cleanly against this schema.
    deposits_expected: float = 0
    deposits_collected: float = 0
    # Legacy alias for deposits_expected. Listed so it is not stripped from the
    # response (the finance dashboard used to read it and always got 0).
    deposits_held: float = 0
    # Dec 2026: same monthly view as the landlord dashboard.
    # monthly_rent_history: [{"month": "YYYY-MM", "expected": float,
    # "collected": float, "deposits_collected": float,
    # "total_receipts": float}, ...] oldest first, current month last.
    collected_this_month: float = 0
    total_receipts_this_month: float = 0
    deposits_collected_this_month: float = 0
    # Dec 2026: period-aligned Property Performance figures for the requested
    # window (default 6 months). `period_totals` is the same object with the
    # six display metrics; the flat fields are provided for simple consumers.
    period_totals: dict = {}
    expected_rent_period: float = 0
    rent_collected_period: float = 0
    deposits_collected_period: float = 0
    total_receipts_period: float = 0
    collection_gap_period: float = 0
    collection_rate_period: float = 0
    monthly_rent_history: list = []


class TenantDashboardResponse(BaseModel):
    tenant: dict
    # Scalar unit/lease are the "primary" (newest active) lease, kept for
    # backward compatibility with the existing Dashboard page.
    unit: Optional[dict] = None
    lease: Optional[dict] = None
    # Aggregate account standing across ALL of the tenant's leases.
    balance: float
    amount_owed: float = 0
    credit: float = 0
    # Multi-lease: every lease this tenant holds, each with its own
    # property_name / unit_name / status / rent / balance.
    leases: list = []
