# DELIVERY_PROGRESS.md

## Group A — Responsive tables, search and pagination
- Status: IMPLEMENTED — TESTS PENDING
- Requirements completed:
  - Client-side search added to Billing and Payments.
  - Existing server pagination preserved.
  - Tables already in responsive wrappers.
- Requirements remaining:
  - Manual verification; focused tests.
- Files changed:
  - frontend/src/features/billing/Billing.jsx
  - frontend/src/features/payments/Payments.jsx
- Tests executed: frontend build passed.
- Failed tests / unresolved issues: none.
- Manual verification required:
  - Search/filter/pagination; mobile layout.
- Dependencies / blockers: None.
- Next recommended action: Manual verification.

## Group B — Financial navigation and fixed application navigation
- Status: IMPLEMENTED — TESTS PENDING
- Requirements completed:
  - Owner sidebar Financial collapsible group created; money second after Dashboard.
  - Financial destinations grouped; standalone duplicates removed.
  - Shell already supports independent scrolling; no changes needed.
- Requirements remaining:
  - Manual verification; mobile avatar/dropdown improvements not changed.
- Files changed:
  - frontend/src/config/navigation.js
- Tests executed: frontend build passed.
- Failed tests / unresolved issues: none.
- Manual verification required:
  - Financial group expand/collapse; routes; active states; mobile.
- Dependencies / blockers: None.
- Next recommended action: Manual verification.

## Group C — Page titles and bulk upload UX
- Status: IMPLEMENTED — TESTS PENDING
- Requirements completed:
  - File-selection buttons labeled "Upload Here" in BatchPayments and BulkUpload.
  - BatchPayments page title aligned to "Batch Upload".
- Requirements remaining:
  - Manual verification; focused tests.
- Files changed:
  - frontend/src/features/payments/BatchPayments.jsx
  - frontend/src/features/bulk-upload/BulkUpload.jsx
- Tests executed: frontend build passed.
- Failed tests / unresolved issues: none.
- Manual verification required:
  - Upload Here visible; file selection/submission works; titles match menu.
- Dependencies / blockers: None.
- Next recommended action: Manual verification.

## Group D — Interactive rent roll details
- Status: IMPLEMENTED — TESTS PENDING
- Requirements completed:
  - Rent roll rows clickable with leading icon and keyboard access.
  - Click navigates to /owner/leases/:leaseId detail.
- Requirements remaining:
  - Manual verification; focused tests.
- Files changed:
  - frontend/src/features/reports/RentRollTable.jsx
- Tests executed: frontend build passed.
- Failed tests / unresolved issues: none.
- Manual verification required:
  - Click row; keyboard Enter/Space; mobile layout.
- Dependencies / blockers: None (uses existing lease detail route).
- Next recommended action: Manual verification.

## Group E — Landlord dashboard and property performance
- Status: IMPLEMENTED — TESTS PENDING
- Requirements completed:
  - Outstanding rent widget listing tenant, property/unit, amount due, balance, status.
  - View action navigates to /owner/billing.
  - Property performance bars for expected/collected/outstanding using summary data.
- Requirements remaining:
  - Manual browser verification; focused tests; property-specific/all-properties behavior already via activePropertyId.
- Files changed:
  - frontend/src/features/dashboard/DashboardContent.jsx
- Tests executed: frontend build passed.
- Failed tests / unresolved issues: none.
- Manual verification required:
  - Dashboard outstanding widget renders; View navigates; property selector updates graph.
- Dependencies / blockers: Groups A/B not implemented; billing destination used as outstanding tenants page.
- Next recommended action: Run manual browser verification and tests.

## Group F — Authentication consistency
- Status: IMPLEMENTED — TESTS PENDING
- Requirements completed:
  - Login inline errors + loading state; no alert()
  - Logout redirects to /login
  - .error-text CSS defined
  - Session expiry redirect intact
  - Direct routes already present
- Requirements remaining:
  - Manual browser verification
  - Focused tests
- Files changed:
  - frontend/src/features/auth/Login.jsx
  - frontend/src/context/AuthContext.jsx
  - frontend/src/styles/components.css
- Tests executed: None yet
- Failed tests / unresolved issues: None
- Manual verification required:
  - Direct /login navigation
  - Login from landing page
  - Logout
  - Session expiry
  - Signup navigation
  - Signup submission
  - Browser refresh on auth routes
  - Invalid credentials and validation errors
- Dependencies / blockers: None
- Next recommended action: Run frontend build/tests and manual verification
