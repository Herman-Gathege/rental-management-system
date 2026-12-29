# backend/tests/api/test_audit_date_filter.py
"""Item E (Dec 2026): Activity History date range (inclusive whole days)."""
import uuid
from datetime import date, datetime

from app.api.routes.audit import list_audit_logs
from app.models.audit_log import AuditLog


def _log(db, org, user, when):
    db.add(AuditLog(
        id=str(uuid.uuid4()), organization_id=org.id, user_id=user.id,
        action="update", entity_type="lease", entity_id=str(uuid.uuid4()),
        description="test", created_at=when,
    ))


def test_audit_date_range(db, org, landlord_user, landlord_membership):
    _log(db, org, landlord_user, datetime(2026, 3, 1, 8, 0))
    _log(db, org, landlord_user, datetime(2026, 3, 15, 23, 30))
    _log(db, org, landlord_user, datetime(2026, 4, 2, 9, 0))
    db.flush()

    def run(**kw):
        return list_audit_logs(
            entity_type=None, entity_id=None, limit=50, offset=0,
            current_user=landlord_user, db=db, **kw,
        )

    assert run()["total"] == 3
    # to_date includes the whole day (23:30 on the 15th).
    assert run(from_date=date(2026, 3, 1), to_date=date(2026, 3, 15))["total"] == 2
    assert run(from_date=date(2026, 4, 1))["total"] == 1
