# Frontend Backlog — Post-Batch A
_As of 2026-12-25_

## Deployed state
- mvp-v2 = deploy/deployment = origin = server: pending deploy

## What shipped (Batch A — partial, 3 commits)
- 3783441 — sidebar labels: Money→Financials, Batch Upload→Batch payment uploads
- c52ae4b — backend Tenant.has_active_lease computed field (additive to Tenant response)
- ff5590d — PageHeader.jsx + DateInput.jsx components created

## Remaining work — one Antigravity chat per item
See original spec for full detail. Batch A remaining: PageHeader injection, Tenants filter UI, Reports Ended option, Payments filters, DateInput wiring, Historical Import UI match. Batch B: export + CRUD. Batch C: unit status + migration.

## Constraints
- No new npm packages (until Batch B), no migration (until Batch C), push mvp-v2 only, no deploy.

# Frontend Backlog — Batch A wiring, Batch B, Batch C
_Last updated: 2026-12-25_

## Who this is for
Anne. Every item here is ready to pick up — no extra context needed. If
something is unclear, look at the referenced existing code (patterns
section) — that's the source of truth.

## Deployed state
- Branch: `mvp-v2` = `deploy/deployment` = origin = server (after deploy)
- Server: `webloom@165.245.251.183` · `/opt/webloom/rental-management-system`
- Alembic head: `f7989751065b` (no migration in Batch A/B; Batch C adds one)
- Resend domain `payments.alphaone.africa` verified for send + receive
- Env on server (all set): `RESEND_API_KEY`, `EMAIL_FROM`, `RESEND_WEBHOOK_SECRET`

## What's already shipped (Batch A — 3 commits, on mvp-v2)
- `3783441` — sidebar labels: Money → Financials, Batch Upload → Batch payment uploads
- `c52ae4b` — backend Tenant has `has_active_lease` computed field (in API response)
- `ff5590d` — `PageHeader.jsx` + `DateInput.jsx` components created (unused so far)

## What remains (10 items)
Batch A wiring (6): A, B, C, D, E, F — components exist, pages need updates
Batch B (3 + npm deps): export (Excel+PDF), full CRUD
Batch C (1 + migration): unit status (blocked/under_repair/freeze)

---

## Patterns already in the app — use these

**Filter bars:** `.filter-search-row` wraps dropdown + search on one row
(gap 8px, stacks to 1-col ≤640px). Inside: `<select className="input filter-dropdown">`
+ `<div className="search-field-with-clear"><input type="search" className="input" />...</div>`.
Example: `Payments.jsx`, `Properties.jsx`, `Tickets.jsx` — copy the shape.

**Search clear button:** `.search-clear-btn` (FiX, conditionally visible when value
present). `.search-field-with-clear` gives the input padding-right 40px.

**Text-style links:** `.btn-link` (no chrome, uses `--primary`). Use for "View all →"
with `<FiArrowRight size={14} aria-hidden="true" />`.

**Panels / cards:** `.dash-panel` (border, padding), `.dash-panel-header`
(flex space-between, title + actions), `.dash-panel-title` (h2 style).

**Page header (currently hand-rolled):** every page has
`<div className="properties-header"><h2>...</h2><Link/button>...</Link></div>`
— item A replaces this with `<PageHeader>`.

**Tables:** `.properties-table` (hover, borders) inside `.properties-table-wrapper`
(scrollable on mobile). Mobile: `.hidden-mobile` / `.hidden-desktop` +
`.property-card.card` cards + `.property-card-header` flex spread.

**Pagination:** `<Pagination currentPage={page} totalPages={totalPages}
onPageChange={setPage} />` (32px compact). Client-side slice — see
`Properties.jsx` for the useMemo + slice pattern (25 per page, reset on filter).
Backend returns all rows for list endpoints — client filters + slices.

**Icons:** Feather only — `react-icons/fi`. Sizes: sidebar 18px, navbar 20px,
KPI badge 18px in 32px box, panel title 16px, row actions 16px.

**KPI cards (dashboard):** `.kpi-grid` → 4 → 2 (≤1024) → 1 (≤640).
`.kpi-card` base + `.kpi-card-primary/-green/-amber/-violet` themes.

**Empty/success/error:** `.empty-state`, `.success-banner`, `.error-text`.
Text only — no icons inside these.

**Responsive:** breakpoint 768px (mobile vs desktop). `.hidden-mobile` /
`.hidden-desktop` utility. Card header spreads via `.property-card-header`.

**No UI library. No chart library. No form library. Plain CSS.**

---

## Files NOT to touch (Anne's own structural work — styling only OK)
- `frontend/src/features/bulk-upload/HistoricalImportPanel.jsx` (styling/wrapper changes only in item F — no logic/state/function-name changes)
- `backend/app/services/payment_batch_service.py`
- `backend/app/api/routes/payment_batch.py`
- `backend/app/services/payment_reconciliation_service.py`
- `backend/app/services/historical_import_service.py`

---

## How to work each item

1. Read the item (below) + grep for the pattern reference files
2. Read each file you'll touch IN FULL
3. Make minimal changes — match existing patterns, do not refactor
4. `cd frontend && npm run build` — must pass
5. `cd backend && pytest tests/ -q` — same pass count, no regressions
6. Commit on `mvp-v2` — **do not push, do not deploy** (someone else deploys)
7. Report: files changed, build/test result, commit SHA

**Deploy cadence:** after every 2-3 items, OR when a batch is done, the
owning dev (Herman) will deploy. Don't deploy yourself.

---

# BATCH A REMAINING — 6 wiring items

## Item A — PageHeader (breadcrumbs) on every dashboard page
**Goal:** replace the hand-rolled `<div className="properties-header"><h2>X</h2></div>`
on every page with `<PageHeader crumbs={[...]} title="X" actions={...} />`.
The component exists at `frontend/src/components/PageHeader.jsx` (from ff5590d)
— read its props first.

**Files:** all dashboard list + detail pages.
List pages: Properties, Units, Tenants, Leases, Billing, Payments,
BatchPayments, Reconciliation, Expenses, Tickets, Reports, History,
Notifications, Team, Settings, Profile, BulkUpload, DashboardContent.
Detail pages: PropertyDetail, UnitDetail, LeaseDetail, TenantDetail,
TicketDetail, ExpenseDetail.

**Breadcrumb pattern:**
- Top-level: `crumbs={[{label: "Tenants"}]}` — 1 crumb (current page only)
- Detail: `crumbs={[{label: "Tenants", to: "/owner/tenants"}, {label: tenantName}]}`
- Sub-list (`/owner/leases/expired`): `[{label:"Leases", to:"/owner/leases"}, {label:"Expired Leases"}]`

**Rules:**
- `title` prop MUST match the sidebar label exactly (existing convention)
- Preserve any existing action buttons in `actions` prop
- Read PageHeader.jsx before writing — adapt props as needed, don't recreate
- Empty crumb array is fine for Dashboard

**Acceptance:**
- [ ] Every dashboard page shows `Dashboard > X` (or `Dashboard > Parent > X`) top-left
- [ ] Breadcrumb is above the page title
- [ ] Clicking a crumb navigates
- [ ] Existing action buttons still work (Report filters, Add Tenant, etc.)
- [ ] `cd frontend && npm run build` passes
- [ ] No duplicate h2 leftover on any page

**Effort:** M (~1-2 hrs)
**Dependencies:** none (PageHeader.jsx exists)

---

## Item B — Tenants Current/Previous filter
**Goal:** add a status filter (All / Current / Previous) to Tenants page.
"Current" = tenant with active lease; "Previous" = tenant with no active lease.
Backend field `has_active_lease: bool` already added (commit c52ae4b).

**Files:**
- `frontend/src/features/tenants/Tenants.jsx`

**Steps:**
1. Add state: `const [statusFilter, setStatusFilter] = useState("");`
2. Add dropdown inside the existing `.filter-search-row` (before the search input):
   ```jsx
   <select className="input filter-dropdown" value={statusFilter}
           onChange={e => setStatusFilter(e.target.value)}
           aria-label="Filter tenants by status">
     <option value="">All tenants</option>
     <option value="current">Current</option>
     <option value="previous">Previous</option>
   </select>