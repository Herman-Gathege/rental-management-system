"""Backend tests for payment and charge edit endpoints (Bundle 1).

Tests call route functions directly with test session to bypass JWT auth,
following the pattern in test_search_and_outstanding.py.

Dec 2026 (role scoping): finance may only edit payments on leases in the
properties assigned to them. The lease now sits on a real property/unit and
the finance user is assigned to that property; one extra test checks that an
unassigned finance user gets 404.
"""
import pytest
import uuid
import json
from datetime import date
from sqlalchemy.orm import Session

from app.api.routes.payments import update_payment
from app.api.routes.charges import update_charge
from app.models.charge import Charge
from app.models.payment import Payment
from app.models.audit_log import AuditLog
from app.models.organization import Organization
from app.models.role import Role
from app.models.users import User
from app.models.organization_member import OrganizationMember
from app.models.tenant import Tenant
from app.models.lease import Lease
from app.models.property import Property
from app.models.unit import Unit
from app.models.property_finance_manager import PropertyFinanceManager
from app.core.roles import LANDLORD, FINANCE, PROPERTY_MANAGER, TENANT


# ─── Fixtures for users with different roles ────────────────────────────────

@pytest.fixture
def test_org(db: Session):
    """Create a test organization without depending on landlord_user."""
    org = Organization(id=str(uuid.uuid4()), name="Test Org", owner_id=str(uuid.uuid4()))
    db.add(org)
    db.flush()
    return org


@pytest.fixture
def roles(db: Session):
    """Create all required roles."""
    landlord_role = Role(id=str(uuid.uuid4()), name=LANDLORD)
    finance_role = Role(id=str(uuid.uuid4()), name=FINANCE)
    pm_role = Role(id=str(uuid.uuid4()), name=PROPERTY_MANAGER)
    tenant_role = Role(id=str(uuid.uuid4()), name=TENANT)
    db.add_all([landlord_role, finance_role, pm_role, tenant_role])
    db.flush()
    return {
        LANDLORD: landlord_role,
        FINANCE: finance_role,
        PROPERTY_MANAGER: pm_role,
        TENANT: tenant_role,
    }


@pytest.fixture
def test_property(db: Session, test_org):
    prop = Property(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        name="Edit Test Property",
        address="1 Test Road",
        city="Nairobi",
        country="Kenya",
    )
    db.add(prop)
    db.flush()
    return prop


@pytest.fixture
def test_unit(db: Session, test_property):
    unit = Unit(
        id=str(uuid.uuid4()),
        property_id=test_property.id,
        name="E1",
        rent_amount=25000,
        is_active=True,
    )
    db.add(unit)
    db.flush()
    return unit


@pytest.fixture
def finance_user(db: Session, test_org, roles, test_property):
    """Finance user assigned to the property the test lease is in."""
    user_id = str(uuid.uuid4())
    user = User(id=user_id, email="finance@test.com", full_name="Finance User", password_hash="test-hash")
    db.add(user)
    member = OrganizationMember(
        id=str(uuid.uuid4()),
        user_id=user_id,
        organization_id=test_org.id,
        role_id=roles[FINANCE].id,
    )
    db.add(member)
    db.add(PropertyFinanceManager(id=str(uuid.uuid4()), property_id=test_property.id, user_id=user_id))
    db.flush()
    return user, member


@pytest.fixture
def unassigned_finance_user(db: Session, test_org, roles):
    """Finance user with no property assignment."""
    user_id = str(uuid.uuid4())
    user = User(id=user_id, email="finance2@test.com", full_name="Unassigned Finance", password_hash="test-hash")
    db.add(user)
    member = OrganizationMember(
        id=str(uuid.uuid4()),
        user_id=user_id,
        organization_id=test_org.id,
        role_id=roles[FINANCE].id,
    )
    db.add(member)
    db.flush()
    return user, member


@pytest.fixture
def landlord_user(db: Session, test_org, roles):
    user_id = str(uuid.uuid4())
    user = User(id=user_id, email="landlord@test.com", full_name="Landlord User", password_hash="test-hash")
    db.add(user)
    member = OrganizationMember(
        id=str(uuid.uuid4()),
        user_id=user_id,
        organization_id=test_org.id,
        role_id=roles[LANDLORD].id,
    )
    db.add(member)
    db.flush()
    return user, member


@pytest.fixture
def pm_user(db: Session, test_org, roles):
    user_id = str(uuid.uuid4())
    user = User(id=user_id, email="pm@test.com", full_name="PM User", password_hash="test-hash")
    db.add(user)
    member = OrganizationMember(
        id=str(uuid.uuid4()),
        user_id=user_id,
        organization_id=test_org.id,
        role_id=roles[PROPERTY_MANAGER].id,
    )
    db.add(member)
    db.flush()
    return user, member


@pytest.fixture
def tenant_user(db: Session, test_org, roles):
    user_id = str(uuid.uuid4())
    user = User(id=user_id, email="tenant@test.com", full_name="Tenant User", password_hash="test-hash")
    db.add(user)
    member = OrganizationMember(
        id=str(uuid.uuid4()),
        user_id=user_id,
        organization_id=test_org.id,
        role_id=roles[TENANT].id,
    )
    db.add(member)
    db.flush()
    return user, member


# ─── Fixtures for tenant, lease, payment, charge ─────────────────────────────

@pytest.fixture
def test_tenant(db: Session, test_org):
    tenant = Tenant(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        full_name="Test Tenant",
        phone="+254725123456",
        alternative_phone=None,
        email=None,
        id_number=None,
        user_id=None,
    )
    db.add(tenant)
    db.flush()
    return tenant


@pytest.fixture
def test_lease(db: Session, test_org, test_tenant, test_unit):
    lease = Lease(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        unit_id=test_unit.id,
        tenant_id=test_tenant.id,
        start_date=date(2026, 1, 1),
        end_date=None,
        rent_amount=25000,
        status="active",
    )
    db.add(lease)
    db.flush()
    return lease


@pytest.fixture
def test_payment(db: Session, test_org, test_tenant, test_lease):
    payment = Payment(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        tenant_id=test_tenant.id,
        lease_id=test_lease.id,
        amount=25000,
        payment_method="mpesa",
        reference="REF123",
        payment_date=date(2026, 1, 15),
        payment_type="rent",
    )
    db.add(payment)
    db.flush()
    return payment


@pytest.fixture
def test_charge(db: Session, test_org, test_lease):
    charge = Charge(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        lease_id=test_lease.id,
        amount=25000,
        amount_paid=0,
        due_date=date(2026, 1, 1),
        billing_month=date(2026, 1, 1),
        status="pending",
        charge_type="rent",
    )
    db.add(charge)
    db.flush()
    return charge


@pytest.fixture
def paid_charge(db: Session, test_org, test_lease):
    """A charge that already has amount_paid > 0."""
    charge = Charge(
        id=str(uuid.uuid4()),
        organization_id=test_org.id,
        lease_id=test_lease.id,
        amount=25000,
        amount_paid=10000,
        due_date=date(2026, 1, 1),
        billing_month=date(2026, 1, 1),
        status="partial",
        charge_type="rent",
    )
    db.add(charge)
    db.flush()
    return charge


# ─── Helper to create Pydantic model instances for payloads ──────────────────

from app.schemas.finance import PaymentUpdate, ChargeUpdate


def payment_update_payload(**kwargs):
    return PaymentUpdate(**kwargs)


def charge_update_payload(**kwargs):
    return ChargeUpdate(**kwargs)


# ─── Test cases ─────────────────────────────────────────────────────────────


class TestPaymentEdit:
    """Tests for PUT /payments/{payment_id}"""

    def test_finance_can_edit_payment(self, db: Session, finance_user, test_payment):
        user, membership = finance_user
        payload = payment_update_payload(amount=30000)

        result = update_payment(
            payment_id=test_payment.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["amount"] == 30000
        assert "updated_at" in result

    def test_unassigned_finance_cannot_edit_payment(self, db: Session, unassigned_finance_user, test_payment):
        user, membership = unassigned_finance_user
        payload = payment_update_payload(amount=30000)

        with pytest.raises(Exception) as exc_info:
            update_payment(
                payment_id=test_payment.id,
                payload=payload,
                deps=(user, membership, db),
            )
        assert exc_info.value.status_code == 404

    def test_landlord_can_edit_payment(self, db: Session, landlord_user, test_payment):
        user, membership = landlord_user
        payload = payment_update_payload(amount=30000)

        result = update_payment(
            payment_id=test_payment.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["amount"] == 30000

    def test_pm_rejected_on_payment_edit(self, db: Session, pm_user, test_payment):
        user, membership = pm_user
        payload = payment_update_payload(amount=30000)

        with pytest.raises(Exception) as exc_info:
            update_payment(
                payment_id=test_payment.id,
                payload=payload,
                deps=(user, membership, db),
            )
        assert exc_info.value.status_code == 403

    def test_tenant_rejected_on_payment_edit(self, db: Session, tenant_user, test_payment):
        user, membership = tenant_user
        payload = payment_update_payload(amount=30000)

        with pytest.raises(Exception) as exc_info:
            update_payment(
                payment_id=test_payment.id,
                payload=payload,
                deps=(user, membership, db),
            )
        assert exc_info.value.status_code == 403

    def test_payment_edit_audit_log_has_old_and_new(self, db: Session, finance_user, test_payment):
        user, membership = finance_user
        old_amount = float(test_payment.amount)
        payload = payment_update_payload(amount=30000)

        update_payment(
            payment_id=test_payment.id,
            payload=payload,
            deps=(user, membership, db),
        )

        # Check audit log
        audit = db.query(AuditLog).filter(
            AuditLog.entity_type == "payment",
            AuditLog.entity_id == test_payment.id,
            AuditLog.action == "update",
        ).first()
        assert audit is not None
        assert audit.old_values is not None
        assert audit.new_values is not None
        old = json.loads(audit.old_values)
        new = json.loads(audit.new_values)
        assert old["amount"] == old_amount
        assert new["amount"] == 30000

    def test_payment_edit_recomputes_settlement(self, db: Session, finance_user, test_payment, test_lease):
        user, membership = finance_user

        # Create a charge for this lease
        charge = Charge(
            id=str(uuid.uuid4()),
            organization_id=test_payment.organization_id,
            lease_id=test_lease.id,
            amount=25000,
            amount_paid=0,
            due_date=date(2026, 1, 1),
            billing_month=date(2026, 1, 1),
            status="pending",
            charge_type="rent",
        )
        db.add(charge)
        db.flush()

        # Edit payment amount
        payload = payment_update_payload(amount=30000)
        update_payment(
            payment_id=test_payment.id,
            payload=payload,
            deps=(user, membership, db),
        )

        # Verify settlement was recomputed (charge should now be paid)
        db.refresh(charge)
        assert float(charge.amount_paid) == 25000  # full charge amount
        assert charge.status == "paid"

    def test_payment_edit_updated_at_is_set(self, db: Session, finance_user, test_payment):
        user, membership = finance_user
        old_updated_at = test_payment.updated_at
        payload = payment_update_payload(amount=30000)

        result = update_payment(
            payment_id=test_payment.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["updated_at"] is not None
        assert result["updated_at"] != old_updated_at

    def test_payment_edit_empty_body_no_audit(self, db: Session, finance_user, test_payment):
        user, membership = finance_user

        # Count audit logs before
        before_count = db.query(AuditLog).filter(
            AuditLog.entity_type == "payment",
            AuditLog.entity_id == test_payment.id,
            AuditLog.action == "update",
        ).count()

        payload = payment_update_payload()
        update_payment(
            payment_id=test_payment.id,
            payload=payload,
            deps=(user, membership, db),
        )

        # No new audit log should be created
        after_count = db.query(AuditLog).filter(
            AuditLog.entity_type == "payment",
            AuditLog.entity_id == test_payment.id,
            AuditLog.action == "update",
        ).count()
        assert after_count == before_count


class TestChargeEdit:
    """Tests for PUT /charges/{charge_id}"""

    def test_finance_can_edit_charge(self, db: Session, finance_user, test_charge):
        user, membership = finance_user
        payload = charge_update_payload(amount=30000)

        result = update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["amount"] == 30000
        assert "updated_at" in result

    def test_landlord_can_edit_charge(self, db: Session, landlord_user, test_charge):
        user, membership = landlord_user
        payload = charge_update_payload(amount=30000)

        result = update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["amount"] == 30000

    def test_pm_rejected_on_charge_edit(self, db: Session, pm_user, test_charge):
        user, membership = pm_user
        payload = charge_update_payload(amount=30000)

        with pytest.raises(Exception) as exc_info:
            update_charge(
                charge_id=test_charge.id,
                payload=payload,
                deps=(user, membership, db),
            )
        assert exc_info.value.status_code == 403

    def test_charge_edit_below_amount_paid_rejected(self, db: Session, finance_user, paid_charge):
        user, membership = finance_user
        payload = charge_update_payload(amount=5000)

        with pytest.raises(Exception) as exc_info:
            update_charge(
                charge_id=paid_charge.id,
                payload=payload,
                deps=(user, membership, db),
            )
        assert exc_info.value.status_code == 400
        assert "Cannot lower charge below amount already paid" in exc_info.value.detail

    def test_charge_edit_amount_paid_zero_allowed(self, db: Session, finance_user, test_charge):
        user, membership = finance_user
        payload = charge_update_payload(amount=20000)

        result = update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["amount"] == 20000

    def test_charge_edit_audit_log_has_old_and_new(self, db: Session, finance_user, test_charge):
        user, membership = finance_user
        old_amount = float(test_charge.amount)
        payload = charge_update_payload(amount=30000)

        update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )

        # Check audit log
        audit = db.query(AuditLog).filter(
            AuditLog.entity_type == "charge",
            AuditLog.entity_id == test_charge.id,
            AuditLog.action == "update",
        ).first()
        assert audit is not None
        assert audit.old_values is not None
        assert audit.new_values is not None
        old = json.loads(audit.old_values)
        new = json.loads(audit.new_values)
        assert old["amount"] == old_amount
        assert new["amount"] == 30000

    def test_charge_edit_recomputes_settlement(self, db: Session, finance_user, test_charge, test_lease):
        user, membership = finance_user

        # Create a payment for this lease
        payment = Payment(
            id=str(uuid.uuid4()),
            organization_id=test_charge.organization_id,
            tenant_id=test_lease.tenant_id,
            lease_id=test_lease.id,
            amount=25000,
            payment_method="cash",
            payment_date=date(2026, 1, 15),
            payment_type="rent",
        )
        db.add(payment)
        db.flush()

        # Edit charge amount to be higher than payment
        payload = charge_update_payload(amount=30000)
        update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )

        # Verify settlement was recomputed (charge should be partial)
        db.refresh(test_charge)
        assert float(test_charge.amount_paid) == 25000
        assert test_charge.status == "partial"

    def test_charge_edit_updated_at_is_set(self, db: Session, finance_user, test_charge):
        user, membership = finance_user
        old_updated_at = test_charge.updated_at
        payload = charge_update_payload(amount=30000)

        result = update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["updated_at"] is not None
        assert result["updated_at"] != old_updated_at

    def test_charge_edit_due_date(self, db: Session, finance_user, test_charge):
        user, membership = finance_user
        new_due = date(2026, 2, 15)
        payload = charge_update_payload(due_date=new_due)

        result = update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )
        assert result["due_date"] == new_due

    def test_charge_edit_empty_body_no_audit(self, db: Session, finance_user, test_charge):
        user, membership = finance_user

        before_count = db.query(AuditLog).filter(
            AuditLog.entity_type == "charge",
            AuditLog.entity_id == test_charge.id,
            AuditLog.action == "update",
        ).count()

        payload = charge_update_payload()
        update_charge(
            charge_id=test_charge.id,
            payload=payload,
            deps=(user, membership, db),
        )

        after_count = db.query(AuditLog).filter(
            AuditLog.entity_type == "charge",
            AuditLog.entity_id == test_charge.id,
            AuditLog.action == "update",
        ).count()
        assert after_count == before_count
