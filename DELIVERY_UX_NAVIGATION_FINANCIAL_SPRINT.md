# AlphaOne — UX/UI Navigation & Financial Delivery Specification

**Status:** Specification only — no application source code changed.  
**Scope:** Frontend UX/UI, navigation, financial reporting, dashboards, authentication consistency.  
**Relationship:** Read alongside `AGENT.md`, `DEPLOYMENT_RULES.md`, and `DEPLOYMENT_AGENT.md`. `DELIVERY_SPRINT_7_5.md` remains the historical record for Sprint 7.5.

---

## 0. Purpose

The user has clarified product goals that the existing delivery document does not sufficiently capture. This document establishes the complete UX/UI delivery specification and a controlled implementation/deployment plan. It is documentation only. No application source code, frontend component, backend service, database model, migration, production configuration, or infrastructure is modified by creating this file.

Implementation order is recommended but adjustable where technical dependencies justify it. Each group is independently reviewable and small enough for Kilo Code Free.

---

## 1. Current implementation map (reconnaissance)

This map is derived from the existing repository and anchors every requirement to real files, routes, and endpoints.

### 1.1 Navigation

**Single source of truth:** `frontend/src/config/navigation.js`

Role menus (`ownerNavigation`, `staffNavigation`, `financeNavigation`, `tenantNavigation`, `superAdminNavigation`) plus bottom-nav arrays.

**Owner sidebar (current order):**
1. Dashboard (`/owner/dashboard`)
2. Rent & Payments (group) → Rent Dashboard (`/owner/billing`), Payment History (`/owner/payments/history`), Batch Upload (`/owner/payments/batch`), Payment Review (`/owner/payments/reconciliation`)
3. Notifications (`/owner/notifications`)
4. Properties (group)
5. Bulk Upload (`/owner/bulk-upload`)
6. Units (group)
7. Tenants (group)
8. Leases (group)
9. Expenses (`/owner/expenses`)
10. Finance Overview (`/owner/finance`)
11. Reports (`/owner/reports`)
12. Tickets (`/owner/tickets`)
13. Team (`/owner/team`)
14. Settings (`/owner/settings`)
15. Profile (`/owner/profile`)

**Rendered by:** `frontend/src/features/dashboard/layout/Sidebar.jsx` (config-driven, collapsible groups with `children`, persisted collapse state in `localStorage`).

**Navbar:** `frontend/src/features/dashboard/layout/Navbar.jsx` — top bar with avatar dropdown (mobile), renders the same role navigation arrays, logout button, property switchers.

**Mobile bottom nav:** `frontend/src/components/BottomNav.jsx` — config-driven from `*BottomNav` arrays in navigation.js, shown below 768px.

**Layout:** `frontend/src/features/dashboard/layout/DashboardLayout.jsx` — `Sidebar` + `Navbar` + `main.dashboard-content` + `BottomNav`. CSS: `frontend/src/styles/layout.css` (`.dashboard-layout` flex `height:100vh overflow:hidden`, `.dashboard-content overflow-y:auto`, `.sidebar overflow-y:auto`).

### 1.2 Data tables

**Billing & Charges:** `frontend/src/features/billing/Billing.jsx` — `GET /charges/`, server-paginated via `useServerPagination` (25/page), status filter, desktop table + mobile card view, `Pagination` component. No search bar.

**Payment History:** `frontend/src/features/payments/Payments.jsx` — `GET /payments/`, server-paginated, property filter, desktop table + mobile cards. No search bar.

**Rent Roll:** `frontend/src/features/reports/RentRollTable.jsx` — plain `<table>`, no pagination, no search, rows not clickable, no leading icon. Data from `GET /reports/rent-roll` (`frontend/src/api/reports.js` → backend `backend/app/api/routes/expense_reports.py:156`).

**Batch payment upload:** `frontend/src/features/payments/BatchPayments.jsx` — file input `accept=".csv"`, native `<input type="file">` with no visible choose-file label, Preview → Record flow, "Clear" button, loading/success/failure banners.

**Bulk upload (properties/units/tenants):** `frontend/src/features/bulk-upload/BulkUpload.jsx` — page title "Bulk Upload".

### 1.3 Auth

**Login:** `frontend/src/features/auth/Login.jsx` — route `/login`, `alert("Login failed")` on error, no loading state, placeholders (no labels), SEO title "Login — AlphaOne …". Reads `?session=expired` query param for session-expired banner.

**Register:** `frontend/src/features/auth/Register.jsx` — route `/register`, loading state, `error-text` CSS class not defined (errors invisible), placeholders only, password strength gauge.

**Auth session:** `frontend/src/context/AuthContext.jsx` — `login`, `register`, `logout` (clears `access_token`, `refresh_token`, `active_property_id`), session restore on refresh via `getMe`.

**API client:** `frontend/src/api/client.js` — axios, Bearer token from localStorage, silent 401 refresh via `POST /auth/refresh`, `clearSessionAndRedirect()` → `window.location.href = "/login?session=expired"` when refresh fails or no refresh token.

**Protected route:** `frontend/src/routes/ProtectedRoute.jsx` — `!user` → `<Navigate to="/login" />`; role mismatch → `/dashboard`; landlord `phone_verified === false` → `/verify-phone`.

**Post-login redirect:** `frontend/src/features/dashboard/DashboardDecision.jsx` — role-based navigate to `/owner`, `/manager`, `/finance`, `/tenant`, `/super-admin`.

**Routes:** `frontend/src/routes/AppRoutes.jsx` — public `/`, `/about`, `/contact`, `/featured`, `/login`, `/register`, `/accept-invite/:token`, `/register-invite/:token`; protected role mounts `/owner/*`, `/manager/*`, `/finance/*`, `/tenant/*`, `/super-admin/*`.

**Landing page auth links:** `frontend/src/pages/public/PublicHome.jsx` — "Get Started" → `/register`, "Sign In" → `/login`. `PublicNavbar.jsx` — Login / Get Started links.

### 1.4 Financial reports

**Reports page:** `frontend/src/features/reports/Reports.jsx` — route `/owner/reports` and `/finance/reports`, page title "Financial Reports", tabs: Rent Roll, Collection, Vendor, Profitability. `ReportFilters` component (property, status, search, dates). Rent roll rows from `GET /reports/rent-roll` (backend returns bare array; columns: tenant_name, property_unit, monthly_rent, deposit_held, balance, balance_status, status, lease_period).

**Backend rent roll service:** `backend/app/services/expense_report_service.py:391` — one row per lease, joins Lease/Tenant/Property/Unit, filters by organization, rent balance considers rent charges/payments only.

### 1.5 Dashboard

**Landlord dashboard:** `frontend/src/features/dashboard/DashboardContent.jsx` — route `/owner/dashboard`, greeting, property switcher ("Viewing: All Properties" / property name), 11 stat cards (Properties, Units, Occupied, Vacant, Active Leases, Tenants, Expected Rent, Collected, Outstanding, Deposits Expected, Deposits Collected), Ticket Overview section (Sprint 6), TicketsSummaryCard, NotificationsCard, Recent Payments 4-row preview with "View all" → `/owner/payments/history`.

**Owner summary API:** `GET /dashboard/owner/summary` (`frontend/src/api/dashboard.js`). Recent payments: `GET /dashboard/finance/recent-payments`.

### 1.6 Bulk upload choose-file label

`BatchPayments.jsx:367-372` — native `<input type="file" accept=".csv">` with no visible label text. BulkUpload panels use similar native file inputs.

### 1.7 Existing safety rules (preserved)

From `AGENT.md`: no autonomous Git mutations (Section 23), no sudo (24), no infrastructure changes unless explicitly instructed (25), no unrelated refactoring (26), public website out of scope (22-24), deployment engineering only when explicitly requested (40). From `DEPLOYMENT_RULES.md`: Git safety (B), deployment authorization (C), database/Alembic safety (D), release management (E), environment configuration (F), verification and rollback (G), scope isolation (J).

---

## 2. Group A — Responsive tables, search and pagination

**Requirement source:** Requirements 1, 2, 6, 11.

### 2.1 Existing files and components

- `frontend/src/features/billing/Billing.jsx` — charges table, server-paginated.
- `frontend/src/features/payments/Payments.jsx` — payment history table, server-paginated.
- `frontend/src/components/Pagination.jsx` — reusable pager.
- `frontend/src/hooks/useServerPagination.jsx` — server pagination hook.
- `frontend/src/api/charges.js` — `getCharges(status, leaseId, propertyId, limit, offset)`.
- `frontend/src/api/payments.js` — `getPayments(tenantId, leaseId, propertyId, limit, offset)`.
- Backend: `GET /charges/` (charges route), `GET /payments/` (payments route) — both return `{items, total, limit, offset}` envelope when `limit` passed, bare array otherwise (backward compatible).

### 2.2 Current implementation behavior

- Billing and Payment History tables already paginate server-side (25/page) with desktop table + mobile card view.
- Horizontal overflow risk: wide tables (Billing has 10 columns) can force sideways scrolling at narrow viewports; mobile card view mitigates but desktop/tablet narrow widths may still overflow.
- No contextual search bar on either table. Search exists only on Tenants (`GET /tenants/?search=`).
- Search/pagination interaction: not applicable today (no search).

### 2.3 Required changes

1. **Fix horizontal sideways scrolling on Billings and Charges page** (`Billing.jsx`): ensure the desktop table container (`properties-table-wrapper`) does not force horizontal page scrolling at any supported viewport. Use `overflow-x: auto` containment on the table wrapper (already the pattern in `layout.css` for `.dashboard-content`), responsive column priorities, wrapping, or accessible record-detail views. Do not hide columns containing important information.
2. **Apply same correction to Payment History** (`Payments.jsx`).
3. **Add a simple contextual search bar to all applicable data tables** across the application: Billing, Payment History, Rent Roll, Properties, Units, Tenants, Leases, Expenses, Tickets, History, Reconciliation.
4. **Search must cover relevant information** for that page's records, not one arbitrary column. E.g. Billing search covers tenant, unit, property, reference; Payment History covers tenant, reference, method, date.
5. **Use appropriate search behavior per dataset:** client-side filtering for small paginated sets where the backend already returns the page, or backend `search`/`q` param where the endpoint supports it (Tenants already has `search`).
6. **Pagination follows a consistent standard pattern:** reuse `useServerPagination` + `<Pagination>` component everywhere.
7. **Pagination works on desktop and mobile.**
8. **Tables and pagination must not force horizontal page scrolling** at desktop, tablet, or mobile.
9. **Preserve sorting, filtering, actions, permissions, existing data behavior.**

### 2.4 Potential regression risks

- Changing response shape of paginated endpoints if `limit` is passed unconditionally (mitigated: keep backward-compatible bare-array-when-no-limit behavior).
- Search param added to endpoints that previously ignored it must not break existing callers.
- Mobile card view must retain all fields shown in desktop table (no loss of important record information).
- Filter + search + page reset interaction must be consistent.

### 2.5 Tests needed

- Frontend: search returns relevant records; search + pagination work together; pagination resets to page 1 when search/filter changes; no horizontal overflow at desktop/tablet/mobile widths; mobile card view renders all fields.
- Backend: paginated endpoints return envelope with `limit`; backward-compatible bare array when no `limit`; search param scoped by organization/role.

### 2.6 Manual browser verification

- Open Billing and Payment History at desktop, tablet (~768px), mobile (~375px) widths; confirm no sideways page scroll.
- Search returns matching records; combine search with status filter; change page then change search → resets to page 1.
- Mobile: table swaps to card view; all fields visible.

### 2.7 Acceptance criteria

- Search returns relevant records.
- Search and pagination work together correctly.
- Pagination resets appropriately when filters or search criteria change.
- No unintended horizontal overflow at desktop, tablet, or mobile widths.
- No loss of important record information or functionality.

---

## 3. Group B — Financial navigation and fixed application navigation

**Requirement source:** Requirements 5 and 8.

### 3.1 Existing files and components

- `frontend/src/config/navigation.js` — `ownerNavigation`, `financeNavigation`, bottom-nav arrays.
- `frontend/src/features/dashboard/layout/Sidebar.jsx` — renders role menu, collapsible groups.
- `frontend/src/features/dashboard/layout/Navbar.jsx` — top navbar, avatar dropdown (mobile), renders navigation arrays.
- `frontend/src/components/BottomNav.jsx` — mobile bottom nav.
- `frontend/src/styles/layout.css` — layout CSS.
- Routes: `AppRoutes.jsx` mounts.

### 3.2 Current implementation behavior

- Owner sidebar order: Dashboard first, then "Rent & Payments" group (not a "Money" item). Money is NOT second after Dashboard as a standalone item.
- Financial destinations are scattered: Rent & Payments group (billing, payment history, batch upload, payment review), Expenses (standalone), Finance Overview (standalone), Reports (standalone). No collapsible "Financial" module grouping them.
- Navbar is not fixed/sticky (it sits inside the scrolling flex column); the Shell is `height:100vh overflow:hidden` with sidebar and main content independent scroll.
- Fixed bottom navigation exists on mobile (`.bottom-nav position: fixed`).
- Mobile avatar dropdown renders all role navigation items as a flat list (groups flattened to children links) plus logout; can require scrolling on roles with many items.

### 3.3 Required changes

#### 3.3.1 Collapsible Financial module in the sidebar

Create a collapsible **Financial** group in the owner sidebar (and finance sidebar where applicable) grouping existing financial destinations only — no new routes:

- Money and payments (map to existing Rent & Payments destinations: Rent Dashboard / Billing, Payment History, Batch Upload, Payment Review)
- Billings and charges (`/owner/billing`, `/finance/billing`)
- Payment history (`/owner/payments/history`, `/finance/payments`)
- Expenses (`/owner/expenses`, `/finance/expenses`)
- Financial reports (`/owner/reports`, `/finance/reports`)
- Rent-related financial records (billing/charges, payment history)
- Other existing money-in and money-out destinations identified in the application

Do not invent new routes. Map existing destinations into the correct module. Avoid duplicating existing menu items.

The Financial group must:
- Expand and collapse (reuse existing `openMenus` toggle pattern in Sidebar.jsx).
- Display a clear active state (reuse `NavLink` active handling).
- Preserve role and permission visibility (LANDLORD sees owner set; FINANCE sees finance set).
- Work on desktop and mobile.
- Avoid duplicating existing menu items (remove from previous locations if moved into the group, or keep single source — do not duplicate).

**Preserve:** Money is second after Dashboard in the owner sidebar unless the user explicitly approves a different arrangement. This means after reorganizing, the owner sidebar order must begin: 1. Dashboard, 2. Money/Financial group (or Money item) immediately after Dashboard. Do not move Money into the top navbar.

#### 3.3.2 Mobile avatar dropdown navigation

Inspect the existing mobile navigation pattern (`Navbar.jsx` avatar dropdown, `BottomNav.jsx`). Improve so users can access destinations without excessive scrolling. Group or expose modules sensibly within the existing dropdown — do not add new destinations, just reorganize exposure.

#### 3.3.3 Application navigation shell

- Keep the top navigation/navbar fixed or sticky so it remains accessible while main content scrolls. Verify fixed navigation does not obscure page content (account for `.dashboard-content` padding-top).
- Preserve existing fixed bottom navigation behavior where applicable (mobile `<768px`).
- Sidebar scrolling, main content scrolling, and navigation behavior must work together without scroll traps.

### 3.4 Potential regression risks

- Changing sidebar order affects muscle memory; preserve Dashboard-first, Money-second.
- Removing items from previous locations to avoid duplication could break deep links or user expectations — keep paths intact, only reorganize grouping.
- Sticky navbar could overlap content; test with padding adjustments.
- Role visibility must not accidentally expose finance-only routes to landlords or vice versa.

### 3.5 Tests needed

- Sidebar: Dashboard first, Financial/Money second for owner; group expands/collapses; active state highlights current route; role-based visibility correct (landlord vs finance vs manager vs tenant); no duplicated items.
- Mobile: bottom nav unchanged; avatar dropdown accessible without excessive scrolling.
- Shell: navbar fixed/sticky; no content obscured; no scroll traps; sidebar and main content scroll independently.

### 3.6 Manual browser verification

- Desktop: owner sidebar shows Dashboard, then Financial group; click through each financial destination; active state correct.
- Mobile: bottom nav shows; avatar dropdown opens, items reachable without excessive scrolling.
- Scroll: long page, sidebar stays in view while content scrolls; navbar stays accessible.

### 3.7 Acceptance criteria

- Collapsible Financial module groups existing financial destinations.
- Expand/collapse works; active state displayed; role/permission visibility preserved.
- Works on desktop and mobile; no duplicated menu items.
- Money remains second after Dashboard in owner sidebar (unless user approves otherwise).
- Mobile avatar dropdown improved; destinations accessible without excessive scrolling.
- Top navbar fixed/sticky; fixed bottom nav preserved; no content obscured; no scroll traps.

---

## 4. Group C — Page titles, menu consistency and bulk upload UX

**Requirement source:** Requirements 3 and 4.

### 4.1 Existing files and components

- `frontend/src/features/payments/BatchPayments.jsx` — page heading "Batch Payment Upload", file input `accept=".csv"`, native input no visible label, Preview/Record/Clear, loading (`loading`, `committing`, `savingForReview`, `templateLoading`), success (`result`, `saveResult`), failure (`error` banners, `alert()` for template download failure).
- `frontend/src/features/bulk-upload/BulkUpload.jsx` — page title "Bulk Upload", sidebar menu label "Bulk Upload".
- `frontend/src/styles/components.css` — `.error-text` not defined (per reconnaissance report).
- `frontend/src/api/paymentBatch.js` — `previewBatch`, `commitBatch`.
- SEO: `Login.jsx` title "Login — AlphaOne …", `Register.jsx` title "Create Account — AlphaOne …".

### 4.2 Current implementation behavior

- Batch upload page heading is "Batch Payment Upload"; sidebar/menu label is "Batch Upload" — slight mismatch.
- File input is a native `<input type="file">` with no visible "choose file" label; the button that triggers preview is labeled "Preview".
- No explicit "Upload Here" choose-file button label.
- Loading states exist; success/failure feedback via banners; `alert()` used for template download failure.
- File selection is not misrepresented as completed upload (nothing recorded until Preview + Record).

### 4.3 Required changes

#### 4.3.1 Bulk upload choose-file button label

- Change the choose-file button label to "Upload Here" on bulk upload flows (Batch Payments and bulk upload panels).
- Preserve actual file-selection and upload behavior (the `<input type="file">` selection and the Preview/Record flow).
- Provide appropriate loading, success, and failure feedback (already present; keep, ensure `alert()` replaced with inline UI where feasible).
- Do not misrepresent file selection as a completed upload (selection ≠ upload; recording happens on explicit confirmation).

#### 4.3.2 Page titles

- Every page title must communicate the action or purpose of the page.
- The title must match the corresponding sidebar/menu name.
- Avoid conflicting labels between navigation, page heading, and breadcrumbs.
- Specifically inspect bulk uploads and batch payment uploads: menu "Batch Upload" vs heading "Batch Payment Upload" vs page title → align.
- Use existing product terminology consistently.

### 4.4 Potential regression risks

- Renaming labels could break automated tests or user documentation that references old labels — coordinate.
- Changing file input to a labeled button must preserve the underlying `onChange`/`ref` behavior (file input ref used to reset DOM value on Clear).

### 4.5 Tests needed

- Choose-file button labeled "Upload Here"; file selection still works; upload proceeds only on explicit confirmation.
- Loading/success/failure feedback present; no `alert()` for upload errors.
- Page title matches sidebar/menu name on bulk upload and batch payment upload pages.
- No conflicting labels between nav, heading, breadcrumbs.

### 4.6 Manual browser verification

- Batch Payment Upload page: button says "Upload Here"; picking a file does not record anything until Preview + Record; loading spinner/disable states work; success and error banners show.
- Bulk Upload page: title matches menu name.

### 4.7 Acceptance criteria

- A user can identify what a page is for from its title.
- Menu name and page title match.
- Upload interaction is clear and accessible.

---

## 5. Group D — Financial report: interactive rent roll

**Requirement source:** Requirement 7.

### 5.1 Existing files and components

- `frontend/src/features/reports/Reports.jsx` — report page, Rent Roll tab, `ReportFilters` (property, status, search, dates).
- `frontend/src/features/reports/RentRollTable.jsx` — plain table, columns: Tenant, Property, Monthly Rent, Deposit Held, Balance, Lease; rows not clickable; no leading icon; no detail view.
- `frontend/src/api/reports.js` — `getRentRoll(opts)` → `GET /reports/rent-roll` (params: property_id, active_only, status, search).
- Backend: `backend/app/api/routes/expense_reports.py:156` `GET /rent-roll`; `backend/app/services/expense_report_service.py:391` `rent_roll()` — one row per lease with tenant_name, property_name, unit_name, monthly_rent, deposit_held, balance, status, start_date, end_date, lease_period.
- CSV export: `GET /rent-roll/csv` with columns tenant_name, property_unit, monthly_rent, deposit_held, balance, balance_status, status, lease_period.

### 5.2 Current implementation behavior

- Rent roll table is a static plain `<table>`; no pagination, no search wired to the backend (Reports.jsx has a `search` state passed to opts but backend `rent_roll` route does not accept `search` — see `expense_reports.py:156` signature which lacks `search`).
- Rows are not clickable; no detail view.
- No leading icon communicating row opens more information.

### 5.3 Required changes

- The rent roll table must support a responsive record-details experience.
- Every rent roll data row must be clickable.
- Add a simple leading icon at the beginning of each row to communicate the row opens more information.
- Clicking any row opens the appropriate detailed view (tenant/lease/unit financial detail). Use existing routes (e.g. `/owner/tenants/:tenantId`, `/owner/leases/:leaseId`, `/owner/properties/:propertyId`) or an appropriately designed detail view. Do not invent backend data.
- The details view must be responsive and readable on mobile and desktop.
- Preserve existing rent roll data, calculations, authorization (organization scoping via `get_user_org`), and financial meaning.
- Inspect the existing rent roll schema before designing the details view (schema above: tenant, property, unit, monthly rent, deposit held, balance, balance status, lease status, lease period, dates).

### 5.4 Potential regression risks

- Making rows clickable could conflict with any future sort-on-click behavior — none exists today.
- Detail view links must respect existing role/route authorization.
- Do not add backend endpoints or invent data; reuse existing lease/tenant/property detail routes.

### 5.5 Tests needed

- Rent roll rows render with leading icon; clicking a row navigates to the detail view.
- Detail view readable on mobile and desktop.
- Existing rent roll data/calculations unchanged; authorization intact.

### 5.6 Manual browser verification

- Open Financial Reports → Rent Roll; each row has a leading icon; clicking a row opens tenant/lease detail; mobile view readable.

### 5.7 Acceptance criteria

- Rent roll table supports responsive record-details experience.
- Every row clickable with leading icon.
- Details view responsive and readable.
- Existing data, calculations, authorization preserved; no invented backend data.

---

## 6. Group E — Landlord dashboard: outstanding rent and property performance

**Requirement source:** Requirements 9 and 10.

### 6.1 Existing files and components

- `frontend/src/features/dashboard/DashboardContent.jsx` — landlord dashboard, 11 stat cards incl. "Outstanding" (`summary.outstanding_balance`), Ticket Overview section, Recent Payments preview.
- `frontend/src/api/dashboard.js` — `getOwnerSummary(activePropertyId)` → `GET /dashboard/owner/summary`.
- `frontend/src/components/PropertySwitcher/` — property selector in navbar.
- `frontend/src/features/dashboard/layout/Navbar.jsx` — renders PropertySwitcher for landlord.
- Backend: `GET /dashboard/owner/summary` (`backend/app/api/routes/dashboard.py`).
- Existing "Outstanding" stat card shows `summary.outstanding_balance`.

### 6.2 Current implementation behavior

- Dashboard has 11 widgets; the most important landlord question ("Who has not paid rent, how much is outstanding, and what does this mean financially?") is answered only by an aggregate "Outstanding" number, not by tenant/property detail.
- No property performance graph on the dashboard.
- Property selector exists in navbar but dashboard graphs do not respond to it beyond the summary cards.

### 6.3 Required changes

#### 6.3.1 Outstanding-rent widget

Create a prominent outstanding-rent widget on the landlord dashboard displaying:
- Tenant
- Property and unit
- Amount due
- Outstanding balance
- Relevant payment status or overdue information
- Financial implications, using available and accurate data

Include a clear **View** action.

**View action destination:** a properly structured page showing tenants who have not paid or owe the landlord. The destination page must use:
- The standard application layout (`DashboardLayout`).
- Contextual search (Group A).
- Responsive pagination (Group A).

Do not fabricate financial calculations. Inspect existing billing (`GET /charges/`), charge, payment (`GET /payments/`), and lease logic. Clearly distinguish overdue rent, unpaid rent, and other outstanding balances where existing data supports that distinction.

Reduce unnecessary widgets. Do not redesign the entire dashboard without reason.

#### 6.3.2 Property performance graph

- Add a graph showing property performance.
- It must respond to the existing property selector (Navbar PropertySwitcher / `activeProperty`).
- When a property is selected, the graph reflects that selection.
- When the selector represents all properties, the graph represents the available aggregate or comparative performance.
- Inspect existing financial data and metrics before selecting graph measures (rent roll balance, collection report, expected vs collected).
- Do not invent revenue, occupancy, or collection figures.
- Preserve date and property filters where applicable.

Use CSS-based bars (existing `Bar` pattern in DashboardContent.jsx) — no new chart library (consistent with "no redesign without reason" and existing stack).

### 6.4 Potential regression risks

- Removing/reducing widgets could remove information users rely on — reduce, don't eliminate, unless clearly unnecessary.
- Outstanding-rent page must not expose tenant data across organization boundaries (backend scoping already exists).
- Graph measures must be derivable from existing endpoints; do not invent new backend metrics.

### 6.5 Tests needed

- Outstanding-rent widget displays tenant, property/unit, amount due, outstanding balance, status, financial implication.
- View action navigates to the unpaid-tenants page with standard layout, search, pagination.
- Graph responds to property selector (selected property vs all properties).
- No fabricated figures; values traceable to billing/payment/lease data.

### 6.6 Manual browser verification

- Dashboard: outstanding-rent widget prominent; View button leads to unpaid tenants page; page has search + pagination; graph updates when property selector changes; "All Properties" shows aggregate.

### 6.7 Acceptance criteria

- Prominent outstanding-rent widget with tenant, property/unit, amount due, outstanding balance, status, financial implication, View action.
- View leads to structured unpaid-tenants page with standard layout, search, responsive pagination.
- Property performance graph responds to selector; all-properties aggregate; no invented figures.
- Dashboard not wholly redesigned; unnecessary widgets reduced.

---

## 7. Group F — Consistent login and signup experience

**Requirement source:** Requirement 12.

### 7.1 Existing files and components

- `frontend/src/features/auth/Login.jsx` — `/login`.
- `frontend/src/features/auth/Register.jsx` — `/register`.
- `frontend/src/context/AuthContext.jsx` — login/register/logout/session restore.
- `frontend/src/api/client.js` — 401 interceptor → `clearSessionAndRedirect()` → `/login?session=expired`.
- `frontend/src/routes/ProtectedRoute.jsx` — `!user` → `/login`.
- `frontend/src/routes/AppRoutes.jsx` — public `/login`, `/register`; protected `/dashboard` decision.
- `frontend/src/pages/public/PublicHome.jsx` — links to `/login`, `/register`.
- `frontend/src/components/public/PublicNavbar.jsx` — Login / Get Started links.
- Backend: `POST /auth/login`, `POST /auth/register`, `POST /auth/refresh`, `POST /auth/forgot-password`, `POST /auth/reset-password` (`backend/app/api/routes/auth.py`).

### 7.2 Current implementation behavior

- Login page shows one version; observed inconsistency per user report (direct `/login`, logout redirect, landing-page navigation may show different/errored versions).
- Login uses `alert()` for errors; no loading state.
- Logout clears tokens but does not necessarily redirect to `/login` (depends on caller).
- Session expiry: 401 interceptor clears session and sets `window.location.href = "/login?session=expired"` (full reload).
- No forgot-password/reset-password pages frontend (backend endpoints exist).
- `.error-text` CSS not defined (Register/VerifyPhone errors invisible).

### 7.3 Required changes

Establish a **single consistent login experience** and a **single consistent signup experience**:

- Every navigation path to login resolves to the same login page (`/login`, `Login.jsx`).
- Every navigation path to signup resolves to the same signup page (`/register`, `Register.jsx`).
- Logout always redirects to the canonical login route (`/login`).
- Landing-page authentication links work (`/login`, `/register`).
- Direct URL access works (refresh at `/login` or `/register`).
- Browser refresh works (session restore via `getMe`; on invalid/expired session, redirect to `/login` with clear message, no loop).
- Users can submit valid login and signup forms successfully.
- Errors handled consistently (inline errors, no `alert()`, defined `.error-text` CSS).
- No redirect loops.
- Existing session-expiry behavior remains intact (401 → refresh → `/login?session=expired`).
- Authentication and backend authorization not weakened (frontend guards are not security controls; backend remains authoritative).

Do not create a competing authentication system or duplicate login/signup implementations.

### 7.4 Potential regression risks

- Changing logout redirect behavior could affect post-logout UX — ensure canonical `/login`.
- Session-expiry redirect must not loop (guard: `if (window.location.pathname !== "/login")` already present in `clearSessionAndRedirect`).
- Do not weaken backend auth; frontend changes are UX only.

### 7.5 Tests needed

- All login paths (direct URL, landing page link, logout redirect, session expiry) render `/login`.
- All signup paths render `/register`.
- Refresh at `/login` and `/register` works without loop.
- Valid login and signup submit successfully.
- Errors shown inline consistently.
- Logout clears session and redirects to `/login`.

### 7.6 Manual browser verification

- Navigate to `/login` directly → login page.
- Click "Sign In" on landing page → login page.
- Click "Get Started" on landing page → signup page.
- Log out → redirected to `/login`.
- Refresh at `/login` → login page (no loop).
- Invalid login → inline error (not alert).
- Expired session → `/login?session=expired` with clear message.

### 7.7 Acceptance criteria

- Every navigation path to login resolves to the same login page.
- Every navigation path to signup resolves to the same signup page.
- Logout always redirects to canonical login route.
- Landing-page auth links work; direct URL access works; browser refresh works.
- Valid login/signup forms submit successfully.
- Errors handled consistently; no redirect loops; session-expiry behavior intact; auth/backend authorization not weakened.

---

## 8. Implementation sequence and rationale

**Recommended order:**

1. **Read-only reconnaissance and route/data mapping** (this document's Section 1). No code changes.
2. **Authentication consistency (Group F).** Foundation: session expiry, login/signup consistency affect every other group (all protected pages depend on stable auth).
3. **Responsive tables, search and pagination (Group A).** Foundation for rent roll details, unpaid-tenants page, and financial tables; reusable `useServerPagination` + `<Pagination>` already exist.
4. **Navigation and fixed application shell (Group B).** Depends on navigation config; affects all pages; small config + CSS changes.
5. **Page titles and bulk upload UX (Group C).** Label/title alignment; independent of other groups.
6. **Rent roll details (Group D).** Depends on Group A (search/pagination on reports) for the details page pattern; uses existing routes.
7. **Landlord dashboard and property performance (Group E).** Depends on Group A (unpaid-tenants page uses search + pagination) and Group B (property selector in navbar already exists).
8. **Regression testing and final review.** Cross-group verification.

**Why this order:** Auth first because it is the gate to all protected flows. Tables/search/pagination next because Groups D and E depend on the standard search + pagination pattern. Navigation before dashboard because the dashboard property selector lives in the navbar. Titles/bulk upload are independent label changes. Rent roll and dashboard come last as they compose earlier groups.

Adjust only if actual technical dependencies justify it (e.g., if a backend endpoint needed for search is discovered to be missing, that backend work surfaces before the frontend group that needs it).

---

## 9. Per-group implementation plan summary

For every group: relevant existing files, existing routes/endpoints, current behavior, required changes, regression risks, tests needed, manual verification steps, acceptance criteria. These are detailed in Sections 2–7 above.

**Priority:** small, surgical changes. Reuse existing components (`Pagination`, `useServerPagination`, `Modal`, `ReportFilters`, `PropertySwitcher`, `Bar`). No new component library. No new backend routes unless required for search (Group A) — prefer extending existing endpoints.

---

## 10. Safety and boundaries (preserved)

- Documentation only in this task: no application source code, frontend component, backend service, database model, migration, production configuration, or infrastructure is modified.
- Preserve all existing safety rules from `AGENT.md` (no autonomous Git mutations, no sudo, no infrastructure changes, no unrelated refactoring, public website out of scope) and `DEPLOYMENT_RULES.md` (Git safety, deployment authorization, database/Alembic safety, release management, environment configuration, scope isolation).
- `DELIVERY_SPRINT_7_5.md` remains the historical record for Sprint 7.5; it is not replaced.

---

## 11. Relationship between the three instruction documents

- `AGENT.md` — project rules, role, objectives, safety boundaries (no Git/sudo/infrastructure), deployment engineering section (40). Updated minimally to reference the two new documents.
- `DEPLOYMENT_RULES.md` — actual AlphaOne infrastructure, deployment authorization, database/Alembic safety, release management, required deployment report. Unchanged unless a genuine conflict exists.
- `DEPLOYMENT_AGENT.md` — restricted, repeatable deployment workflow (`deploy/deployment` branch → DigitalOcean server → versioned release → backup → Alembic → build → migrate → restart → verify → report). References `AGENT.md` and `DEPLOYMENT_RULES.md`.
- `DELIVERY_UX_NAVIGATION_FINANCIAL_SPRINT.md` (this file) — the UX/UI delivery specification (Groups A–F), implementation sequence, acceptance criteria.

**Flow:** `AGENT.md` governs what the agent may do; `DEPLOYMENT_AGENT.md` governs how an approved release is deployed; this document governs what UX/UI work is implemented. Deployment is separate from implementation and requires explicit user request.
