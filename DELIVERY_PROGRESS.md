# DELIVERY_PROGRESS.md

> Sprint 7.5 completion / dashboard recovery. This file records **actual** results
> from the working tree at the time of writing. Commands marked PASS were executed
> and observed. No production deployment was performed by the agent (see the
> deployment gate at the bottom).

## Critical production defect — owner dashboard "Could not load your dashboard."

- **Root cause:** `frontend/src/features/dashboard/DashboardContent.jsx` called
  `getOwnerSummary()` and `getFinanceRecentPayments()` but never imported them.
  At runtime the effect threw a `ReferenceError`, which the `try/catch` swallowed
  and surfaced as the generic fallback `"Could not load your dashboard."`.
  The same class of defect existed in `Billing.jsx` and `Payments.jsx`, which
  referenced an undefined `showingFrom` and would throw whenever any rows existed.
- **Fix:**
  - Imported `getOwnerSummary`, `getFinanceRecentPayments` from `../../api/dashboard`.
  - Defined `showingFrom` in `Billing.jsx` and `Payments.jsx`.
- **Regression test:** `frontend/src/features/dashboard/DashboardContent.test.jsx`
  (fails if the import regresses or the summary request does not fire).
- **Status:** FIXED — frontend build PASS, 38 frontend tests PASS.

## Group A — Responsive tables, search and pagination
- Status: COMPLETE (automated tests PASS)
- Requirements completed:
  - Backend full-dataset `search` added to `GET /charges/` and `GET /payments/`
    (org-scoped, composes with filters + pagination; bare-array behaviour preserved
    when `limit` is omitted).
  - Frontend Billing and Payments pass `search` to the backend and reset to page 1
    on search/filter change (search now covers the full dataset, not the current page).
  - Payments search input kept mounted during loading (was unmounting mid-type).
- Files changed:
  - backend/app/api/routes/charges.py, backend/app/api/routes/payments.py
  - frontend/src/api/charges.js, frontend/src/api/payments.js
  - frontend/src/features/billing/Billing.jsx, frontend/src/features/payments/Payments.jsx
- Tests executed: `npm test` (Billing + Payments search/pagination) PASS;
  `pytest tests/api/test_search_and_outstanding.py` PASS.
- Remaining: manual browser verification at desktop/tablet/mobile widths.

## Group B — Financial navigation and fixed application shell
- Status: COMPLETE (automated tests PASS)
- Requirements completed:
  - Owner sidebar second item renamed to the exact `Money` label (was `Financial`),
    immediately after Dashboard; all financial destinations preserved under it.
  - No duplicated top-level items; mobile bottom nav unchanged; shell already
    supports independent scroll (no CSS change required).
- Files changed: frontend/src/config/navigation.js
- Tests executed: `npm test` (navigation order / Money label / role visibility) PASS.
- Remaining: manual browser verification of expand/collapse and mobile dropdown.

## Group C — Page titles and bulk upload UX
- Status: COMPLETE (source-verified; no code change required)
- Verified in source:
  - "Upload Here" file-selection labels present in `BatchPayments.jsx` and `BulkUpload.jsx`.
  - Page headings match menu labels ("Batch Upload", "Bulk Upload").
  - Preview-before-record flow and inline error/success banners present.
- Tests executed: none added (behaviour already present; covered indirectly by build).
- Remaining: manual browser verification of invalid/empty file handling.

## Group D — Interactive rent roll
- Status: COMPLETE (automated tests PASS)
- Requirements completed:
  - Clickable rows, leading indicator, keyboard Enter/Space, navigation to
    `/owner/leases/:leaseId` (already present; now covered by tests).
  - Backend `GET /reports/rent-roll` now accepts `search`, `limit`, `offset`
    (backward-compatible: bare array when `limit` omitted).
  - Reports page wires Rent Roll search + server pagination with result counts.
- Files changed:
  - backend/app/api/routes/expense_reports.py
  - frontend/src/features/reports/Reports.jsx
- Tests executed: `npm test` (RentRollTable interactions) PASS;
  `pytest tests/api/test_search_and_outstanding.py` (rent-roll search/pagination) PASS.
- Remaining: manual browser verification.

## Group E — Landlord dashboard outstanding rent + property performance
- Status: COMPLETE (automated tests PASS)
- Requirements completed:
  - Outstanding Rent widget lists rent-only charges with a positive balance
    (deposits excluded); Property Performance bars for expected/collected/outstanding.
  - "View" now leads to a dedicated `/owner/outstanding-rent` page (standard layout,
    full-dataset search, server pagination, empty/loading/error states) instead of
    the general Billing page. Backed by `GET /charges/?status=outstanding`.
- Files changed:
  - frontend/src/features/billing/OutstandingRent.jsx (new)
  - frontend/src/routes/AppRoutes.jsx
  - frontend/src/features/dashboard/DashboardContent.jsx
  - backend/app/api/routes/charges.py (`status=outstanding`)
- Tests executed: `npm test` (dashboard widget + OutstandingRent page) PASS.
- Remaining: manual browser verification of property selector updating figures.

## Group F — Authentication and session behaviour
- Status: COMPLETE (source-verified; automated tests PASS for Login)
- Verified in source:
  - Login inline errors + loading state, no `alert()`; logout redirects to `/login`;
    session restore via `getMe`; 401 single-flight refresh → `/login?session=expired`.
  - `.error-text` CSS defined (components.css).
- Tests executed: `npm test` (Login success/failure/loading/session-expired) PASS.
- Remaining: manual browser verification of refresh/expiry across roles.

## Automated test results (executed)
- Frontend: `cd frontend && npm test` → **38 passed / 0 failed** (7 files).
- Frontend build: `cd frontend && npm run build` → **PASS**.
- Backend: `cd backend && ./venv/bin/python -m pytest -q` → **128 passed / 0 failed**
  (includes 5 new route tests in `tests/api/test_search_and_outstanding.py`).
- Lint: no `no-undef` errors in changed files. Pre-existing repo-wide
  `react-hooks/set-state-in-effect` and one unused `roleLabel` prop remain (not
  introduced by this work; `npm run lint` was already failing repo-wide before).

## Known limitations
- No automated frontend test for Group C upload flows (behaviour already present;
  manual verification still required).
- No backend DB migration is required (code-only change). Production Alembic
  current == head == `c9d0e1f2a3b4`.
- Manual/browser and authenticated production verification are NOT performed by the
  agent; they require the redeployed build and the authorized production account.

## Deployment gate (not executed by the agent)
The agent does not perform Git mutations (AGENT.md §23). The working tree contains
uncommitted changes, so no approved commit exists to deploy. Production is currently
serving a stale frontend bundle that contains the dashboard defect. Redeployment
requires the user to commit the changes, then run the approved deployment workflow.
Exact commands are provided in the final report.