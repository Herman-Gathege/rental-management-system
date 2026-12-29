<!-- doc/FONTEND_BACKLOG_2026-12-25.md-->
# Frontend Backlog — Anne
_Last updated: 2026-12-25_

## Who this is for
Anne. Every item here is ready to pick up — no extra context needed.
If something is unclear, the referenced existing code is the source of
truth. Read the patterns section first.

## Deployed state
- Branch: `mvp-v2` = `deploy/deployment` = origin = server (after deploy)
- Server: `webloom@165.245.251.183` · `/opt/webloom/rental-management-system`
- Alembic head: `f7989751065b` (no migration in Batch A/B; Batch C adds one)
- Resend domain `payments.alphaone.africa` verified for send + receive
- Env on server (all set): `RESEND_API_KEY`, `EMAIL_FROM`, `RESEND_WEBHOOK_SECRET`

## What's already shipped (Batch A — 3 commits on mvp-v2)
- `3783441` — sidebar labels: Money → Financials, Batch Upload → Batch payment uploads
- `c52ae4b` — backend Tenant has `has_active_lease` computed field (in API response)
- `ff5590d` — `PageHeader.jsx` + `DateInput.jsx` components created (unused so far)

## What remains (10 items)
- **Batch A wiring (6):** A, B, C, D, E, F — components exist, pages need updates
- **Batch B (3 + npm deps):** export (Excel+PDF), full CRUD
- **Batch C (1 + migration):** unit status (blocked / under_repair / freeze)

---

# Common patterns — copy from these

**Filter bars:** `.filter-search-row` wraps dropdown + search on one row
(gap 8px, stacks to 1-col ≤640px). Inside:
`<select className="input filter-dropdown">` +
`<div className="search-field-with-clear"><input type="search" className="input" />...</div>`.
Example: `Payments.jsx`, `Properties.jsx`, `Tickets.jsx`.

**Search clear button:** `.search-clear-btn` (FiX, visible only when value
present). `.search-field-with-clear` gives the input padding-right 40px.

**Text-style links:** `.btn-link` (no chrome, uses `--primary`). For
"View all →" add `<FiArrowRight size={14} aria-hidden="true" />`.

**Panels / cards:** `.dash-panel` (border, padding), `.dash-panel-header`
(flex space-between, title + actions), `.dash-panel-title` (h2 style).

**Page header (currently hand-rolled):** every page has
`<div className="properties-header"><h2>...</h2><Link/button>...</Link></div>`
— Item A replaces this with `<PageHeader>`.

**Tables:** `.properties-table` (hover, borders) inside
`.properties-table-wrapper` (scrollable on mobile). Mobile:
`.hidden-mobile` / `.hidden-desktop` + `.property-card.card` cards +
`.property-card-header` flex spread.

**Pagination:** `<Pagination currentPage={page} totalPages={totalPages}
onPageChange={setPage} />` (32px compact). Client-side slice — see
`Properties.jsx` for the useMemo + slice pattern (25 per page, reset on
filter). Backend returns all rows for list endpoints — client filters + slices.

**Icons:** Feather only — `react-icons/fi`. Sizes: sidebar 18px, navbar
20px, KPI badge 18px in 32px box, panel title 16px, row actions 16px.

**KPI cards (dashboard):** `.kpi-grid` → 4 → 2 (≤1024) → 1 (≤640).
`.kpi-card` base + `.kpi-card-primary/-green/-amber/-violet` themes.

**Empty / success / error:** `.empty-state`, `.success-banner`,
`.error-text`. Text only — no icons inside these.

**Responsive:** breakpoint 768px. `.hidden-mobile` / `.hidden-desktop`.
Card header spreads via `.property-card-header`.

**No UI library. No chart library. No form library. Plain CSS.**

---

# Files NOT to touch (Anne's own structural work — styling only OK)
- `frontend/src/features/bulk-upload/HistoricalImportPanel.jsx` (styling/wrapper only in Item F — no logic/state/function-name changes)
- `backend/app/services/payment_batch_service.py`
- `backend/app/api/routes/payment_batch.py`
- `backend/app/services/payment_reconciliation_service.py`
- `backend/app/services/historical_import_service.py`

---

# How to work each item
1. Read the item below + grep for the pattern reference files
2. Read every file you'll touch IN FULL
3. Make minimal changes — match existing patterns, do not refactor
4. `cd frontend && npm run build` — must pass
5. `cd backend && pytest tests/ -q` — same pass count, no regressions
6. Commit on `mvp-v2` — **do not push, do not deploy** (Herman deploys)
7. Report: files changed, build/test result, commit SHA

**Deploy cadence:** after every 2-3 items, or when a batch completes,
Herman will deploy. Do not deploy yourself.

---

# Batch A Remaining — 6 wiring items

## Item A — PageHeader (breadcrumbs) on every dashboard page
**Goal:** replace the hand-rolled `<div className="properties-header"><h2>X</h2></div>` on every page with `<PageHeader crumbs={[...]} title="X" actions={...} />`. Component exists at `frontend/src/components/PageHeader.jsx` (from ff5590d) — read its props first.

**Files:** all dashboard list + detail pages.
- List pages: Properties, Units, Tenants, Leases, Billing, Payments, BatchPayments, Reconciliation, Expenses, Tickets, Reports, History, Notifications, Team, Settings, Profile, BulkUpload, DashboardContent
- Detail pages: PropertyDetail, UnitDetail, LeaseDetail, TenantDetail, TicketDetail, ExpenseDetail

**Steps:**
1. Read `PageHeader.jsx` props (adapt if different — do not recreate)
2. On every page — replace `<div className="properties-header"><h2>X</h2></div>` with `<PageHeader crumbs={[...]} title="X" actions={...} />`
3. Breadcrumb patterns:
   - Top-level: `crumbs={[{label: "Tenants"}]}` — 1 crumb (current page only)
   - Detail: `crumbs={[{label: "Tenants", to: "/owner/tenants"}, {label: tenantName}]}`
   - Sub-list (`/owner/leases/expired`): `[{label:"Leases", to:"/owner/leases"}, {label:"Expired Leases"}]`
   - Dashboard: empty crumb array
4. Preserve existing action buttons in the `actions` prop

**Rules:**
- `title` prop MUST match the sidebar label exactly (existing convention)
- No duplicate h2 left behind on any page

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
**Goal:** add a status filter (All / Current / Previous) to Tenants page. "Current" = tenant with active lease; "Previous" = tenant with no active lease. Backend field `has_active_lease: bool` already added (c52ae4b).

**Files:**
- `frontend/src/features/tenants/Tenants.jsx`

**Steps:**
1. Add state: `const [statusFilter, setStatusFilter] = useState("");`
2. Add dropdown inside the existing `.filter-search-row` before the search input:
   ```jsx
   <select className="input filter-dropdown" value={statusFilter}
           onChange={e => setStatusFilter(e.target.value)}
           aria-label="Filter tenants by status">
     <option value="">All tenants</option>
     <option value="current">Current</option>
     <option value="previous">Previous</option>
   </select>
   ```
3. In the existing filtered useMemo — add:
   ```js
   if (statusFilter === "current" && !t.has_active_lease) return false;
   if (statusFilter === "previous" && t.has_active_lease) return false;
   ```
4. Add `statusFilter` to the useMemo deps + the page-reset useEffect.

**Acceptance:**
- [ ] Dropdown appears next to search
- [ ] "Current" shows tenants with active leases only
- [ ] "Previous" shows tenants without active leases
- [ ] "All" shows everyone (default)
- [ ] Page resets to 1 when the filter changes
- [ ] Pagination works correctly with each filter
- [ ] Build passes

**Effort:** S (~30 min)
**Dependencies:** none (backend field exists)

---

## Item C — Reports status dropdown: add "Ended"
**Goal:** Reports' status dropdown has only Active/Terminated — add "Ended" so landlords can report on ended leases.

**Files:**
- `frontend/src/features/reports/ReportFilters.jsx` (~lines 70-73 — status select)
- If needed: `backend/app/api/routes/expense_reports.py` or `reports.py` — check if `status` is whitelisted; if yes, add `'ended'`

**Steps:**
1. Add `<option value="ended">Ended</option>` to status dropdown
2. Grep backend for the reports route — check if `status` param is validated against a list. If it is, add `"ended"` to the whitelist.
3. If backend accepts any string (no whitelist) — no backend change needed.

**Acceptance:**
- [ ] Status dropdown shows: (All /) Active / Ended / Terminated
- [ ] Selecting "Ended" filters reports to ended leases
- [ ] Build + backend tests pass

**Effort:** S (~15 min)
**Dependencies:** none

---

## Item D — Payments filters: status + date range
**Goal:** Payments page has only search today. Add:
- A status dropdown (`payment_method` OR `payment_type` — pick whichever the backend supports on `GET /payments/`; if both, both dropdowns)
- From/To date range via `<DateInput>` (component exists from ff5590d)

**Files:**
- `frontend/src/features/payments/Payments.jsx`
- Possibly `backend/app/api/routes/payments.py` (if backend doesn't support the needed query params — add them, additive)

**Steps:**
1. Read `backend/app/api/routes/payments.py` `list_payments` — list the Query params it accepts today (search, tenant_id?, payment_method?, payment_type?, from_date?, to_date?, ...). Report what exists.
2. If backend supports `payment_method` OR `payment_type` — add that dropdown to `.filter-search-row`:
   - payment_method: All / Cash / M-Pesa / Bank
   - payment_type: All / Rent / Deposit
3. Add `<DateInput>` from+to to `.filter-search-row` (see Item E — coordinate if doing both together)
4. If backend doesn't support these params — client-side filter on fetched rows:
   - `payment_date` field for date range
   - `payment_method` / `payment_type` fields for the dropdown
5. Reset page to 1 when any filter changes (useEffect deps)

**Acceptance:**
- [ ] Payments page has method/type dropdown + date range pickers
- [ ] Filters actually filter (server-side or client-side — whichever path taken)
- [ ] Pagination resets on filter change
- [ ] Clearing filters restores full list
- [ ] Build + tests pass

**Effort:** S/M (~1 hr)
**Dependencies:** DateInput.jsx (exists — read its props before use)
**Note:** If combining D + E, do them in one commit — filter row gets both new dropdown + date inputs together.

---

## Item E — DateInput wiring across filter bars
**Goal:** standardize date inputs across the app. `DateInput.jsx` component exists from ff5590d (calendar icon + styled input). Wire into every filter bar that needs a date range.

**Files:**
- `frontend/src/features/reports/ReportFilters.jsx` — replace raw `<input type="date">` at ~100, ~114 with `<DateInput>`. Keep existing query logic identical (do NOT change how start/end date params are sent).
- `frontend/src/features/bulk-upload/HistoricalImportPanel.jsx:213` — replace the raw date input with `<DateInput>`. **STYLING ONLY** — do not touch handlers, state, fetch, or function names (Anne's file).
- `frontend/src/features/payments/Payments.jsx` — add from/to DateInput (part of Item D — if doing both together, one commit)
- `frontend/src/features/billing/Billing.jsx` — add from/to DateInput (client-side filter on `due_date`)
- `frontend/src/features/expenses/Expenses.jsx` — add from/to DateInput (client-side on `expense_date`)
- `frontend/src/features/tickets/Tickets.jsx` — add from/to DateInput (client-side on `created_at`)
- `frontend/src/features/history/History.jsx` — add from/to DateInput (client-side on `created_at`)

**Steps:**
1. Read `frontend/src/components/DateInput.jsx` — confirm props (likely `{ value, onChange, ariaLabel, min, max }` — adapt if different)
2. Wire into each filter bar's `.filter-search-row` — from + to pair
3. Client-side date filter on fetched array (all list endpoints return full arrays):
   ```js
   if (fromDate && new Date(item.<dateField>) < new Date(fromDate)) return false;
   if (toDate && new Date(item.<dateField>) > new Date(toDate)) return false;
   ```
   Date fields per page: Reports (existing query), Payments (`payment_date`), Billing (`due_date`), Expenses (`expense_date`), Tickets (`created_at`), History (`created_at`).
4. Reset page to 1 when dates change

**Do NOT add to:** Properties, Units, Team, Notifications, Reconciliation (no natural date filter)

**Acceptance:**
- [ ] Reports + Historical Import use DateInput (visual upgrade only)
- [ ] Payments + Billing + Expenses + Tickets + History each have from/to DateInput
- [ ] Each filters rows correctly when set
- [ ] Clearing a date restores full list
- [ ] Pagination resets on date change
- [ ] Build passes

**Effort:** M (~1 hr, 6 files)
**Dependencies:** DateInput.jsx (exists)
**Note:** Coordinate with Item D — if doing both, one commit for Payments.

---

## Item F — Historical Import UI matches other bulk panels
**Goal:** `HistoricalImportPanel.jsx` uses inline styles + a different layout. Match the Properties/Units/Tenants `PreviewableUploadPanel` cards from `BulkUpload.jsx:157-228`.

**Files:**
- `frontend/src/features/bulk-upload/HistoricalImportPanel.jsx`

**Reference:** read `frontend/src/features/bulk-upload/BulkUpload.jsx:157-228` (PreviewableUploadPanel) — match:
- Outer wrapper: same card class (`card` or `dash-panel` — whichever the others use)
- Heading: `<h2 className="dash-panel-title">Historical Import</h2>` (or whatever the others use)
- Button row: `.btn .btn-secondary .btn-sm` for template download; `.btn .btn-primary` for Preview / Confirm
- Result block: `.success-banner` / `.error-text`
- Table: `.properties-table`
- Remove inline style objects where a CSS class equivalent exists

**CONSTRAINTS — CRITICAL:**
- **STYLING ONLY.** Do NOT change any of: state, handlers, fetch calls, function names, prop names, the `ImportBlocked` error logic, or the CSV/XLSX parsing flow.
- Anne's file — structural refactor forbidden. Only outer JSX + CSS class changes.
- If a needed class doesn't exist, add it to `components.css` (additive).

**Acceptance:**
- [ ] Historical Import card has the same visual chrome as the other 3 panels
- [ ] Buttons styled with existing `.btn .btn-primary` / `.btn-secondary`
- [ ] Table uses `.properties-table`
- [ ] Import flow works exactly as before (test upload → preview → commit)
- [ ] Build passes

**Effort:** S (~30 min)
**Dependencies:** none

---

# Batch B — export + full CRUD
**Requires adding npm packages:** `xlsx`, `jspdf`, `jspdf-autotable`
Run `cd frontend && npm install xlsx jspdf jspdf-autotable` in this batch.

## Item 1 — Print / Export to Excel + PDF on all tables
**Goal:** add an "Export" dropdown/menu to every list table header.

**Files:**
- Create: `frontend/src/components/ExportMenu.jsx` (reusable button — dropdown with "Excel (.xlsx)" and "PDF (.pdf)" options)
- Create: `frontend/src/utils/exportTable.js` (helper — takes `{ columns, rows, filename }` → triggers xlsx write or jspdf-autotable generate, downloads the file)
- Apply to tables: Properties, Units, Tenants, Leases, Payments, Charges (Billing), Tickets, Expenses, Audit Log (History), Reconciliation, Reports.
- Tests page (if it has a table): add
- Settings/Team/Notifications — skip unless they have real data tables

**Steps:**
1. Build ExportMenu + exportTable
2. In each list page — add `<ExportMenu columns={...} rows={filteredData} filename="x" />` into the actions area of the page header (or into the `.filter-search-row` area if no header actions exist)
3. Row data should reflect the CURRENT filter + search state (use the filtered useMemo output, not the raw fetched list)
4. Column definitions — match the visible table columns (label + accessor)

**Acceptance:**
- [ ] Every listed page has an Export button (dropdown with Excel + PDF)
- [ ] Excel file opens correctly in LibreOffice / Excel — headers match visible table
- [ ] PDF file renders table correctly — readable at A4
- [ ] Export respects current filters (filter Payments → export → only filtered rows appear)
- [ ] Empty table → export produces file with headers only (or button disabled)
- [ ] Build passes

**Effort:** L (~3-4 hrs)
**Dependencies:** npm install xlsx jspdf jspdf-autotable

---

## Item 3 — Leases export Excel + PDF
**Goal:** same as Item 1, scoped to Leases.

**Files:**
- `frontend/src/features/leases/Leases.jsx`

**Steps:** reuse ExportMenu from Item 1 — add to Leases page header actions with current filtered rows.

**Acceptance:**
- [ ] Leases page has Export button (Excel + PDF)
- [ ] Export respects current filter + search state
- [ ] Build passes

**Effort:** S (~15 min)
**Dependencies:** Item 1 done first (ExportMenu component must exist)

---

## Item 7 — Full CRUD for Properties, Units, Tenants
**Goal:** users can delete Properties, Units, Tenants from the UI. Delete exists on backend for Units + Tenants; Properties needs a new route.

**Files:**
- Backend: `backend/app/api/routes/properties.py` (new DELETE route for properties)
- Frontend: `frontend/src/api/properties.js` (add `deleteProperty` function)
- Frontend pages: `Properties.jsx` / `UnitDetail.jsx` (or list row) / `TenantDetail.jsx` (or list row) — add delete button + confirm dialog
- Reuse existing `deleteUnit` (api/units.js) / `deleteTenant` (api/tenants.js) — they exist today
- `frontend/src/components/ConfirmDialog.jsx` — if not present, use `window.confirm` (existing pattern)

**Steps:**
1. Backend — add `DELETE /properties/{property_id}` route in `backend/app/api/routes/properties.py`. Role: LANDLORD only (same as create/edit). Handle cascade (units, leases, charges?) — if not safe, return 400 with a message asking to delete dependent items first.
2. Frontend — `api/properties.js`: `export const deleteProperty = (id) => API.delete(\`/properties/${id}\`)`
3. Properties.jsx — add "Delete" action per row (or on PropertyDetail). Confirm dialog. On success → refetch list.
4. UnitDetail.jsx + TenantDetail.jsx — add Delete button (calls existing deleteUnit / deleteTenant). Confirm dialog. On success → navigate to list.
5. All actions LANDLORD-only (existing route gating).

**Acceptance:**
- [ ] Properties: delete button works → property removed from DB → list refreshes
- [ ] Units: delete button works (uses existing API)
- [ ] Tenants: delete button works (uses existing API)
- [ ] All deletes require confirmation
- [ ] Deleting a property with dependent units/leases: either succeeds with cascade OR returns a clear error ("Delete units first") — pick one and report which
- [ ] Backend tests pass — add 1-2 test cases for property delete
- [ ] Build passes

**Effort:** M (~2 hrs)
**Dependencies:** none (backend route + frontend wiring)

---

# Batch C — unit status + migration
**This batch requires an Alembic migration.** Coordinate with Herman before running — migration state on server must be verified first.

## Item 9 — Unit status: blocked, under_repair, freeze
**Goal:** owners can mark a unit as blocked or under_repair, and optionally freeze it (excluded from billing). Roles: LANDLORD only (already enforced by route).

---

# Batch D — Outstanding views: include all charge types (live bug)

## Item 12 — Outstanding views exclude water/garbage/electricity/service_charge charges

**Reported by:** Herman — after D14.3 water meter billing went live, dashboard shows rent outstanding only. Water/garbage/electricity/service_charge charges ARE generated (D14.3 tests pass) but not surfaced in outstanding views.

**Root cause:** three places all filter `charge_type == "rent"` when calculating or displaying outstanding:

Backend (`backend/app/services/dashboard_service.py` — grep `charge_type == "rent"`):
- `total_charged` — used to compute `outstanding_balance = total_charged - total_collected`
- `overdue_charges` count — charges with `due_date < today AND amount_paid < amount`

Backend (`backend/app/api/routes/charges.py` — grep `charge_type == "rent"`):
- `list_charges` when `status == "outstanding"` — filter excludes water

Frontend (`frontend/src/features/dashboard/DashboardContent.jsx`):
- `outstandingCharges` useMemo — `charge_type === "rent" && balance > 0`

**Fix:** change `charge_type == "rent"` → `charge_type != "deposit"` in all four places. Deposits stay excluded.

**Files:**
- `backend/app/services/dashboard_service.py`
- `backend/app/api/routes/charges.py`
- `frontend/src/features/dashboard/DashboardContent.jsx`
- `frontend/src/features/billing/Billing.jsx` (check outstanding filter if exists)

**Steps:**
1. grep backend for `charge_type == "rent"` and `Charge.charge_type == "rent"` — list every match with file:line. Do the same in frontend for `charge_type === "rent"` / `.charge_type === "rent"`. This gives the exact fix surface.
2. In `dashboard_service.py` — change both `total_charged` and `overdue_charges` filters from `charge_type == "rent"` → `charge_type != "deposit"`
3. In `charges.py` — same change for `list_charges` outstanding branch
4. In `DashboardContent.jsx` — change `outstandingCharges` useMemo filter to `c.charge_type !== "deposit" && balance > 0`
5. In `Billing.jsx` — check outstanding tab filter, apply same fix
6. **Optional rename (confirm with Herman before doing):** dashboard panel "Outstanding Rent" → "Outstanding Charges" or "Outstanding"
7. **Add 1 test:** `test_water_charge_in_outstanding_balance` — create water charge + payment, assert `outstanding_balance` includes water balance

**Out of scope (report to Herman, do not fix):**
- `monthly_rent_history.expected` uses `charge_type == "rent"` — "Rent Collected · This Month" KPI's expected value is rent-only. Semantically related but separate issue.
- "Rent Collected · This Month" collected uses `Payment.payment_type == "rent"` (all payments still use this type even when paying water charges). Both KPIs may warrant a renaming conversation after this fix.

**Acceptance:**
- [ ] `outstanding_balance` (owner summary API) includes water/garbage/electricity/service_charge charges with `amount_paid < amount`
- [ ] `overdue_charges` count includes non-deposit charge types
- [ ] `GET /charges/?status=outstanding` returns water charges too
- [ ] Dashboard "Outstanding" KPI reflects water charges
- [ ] Dashboard Outstanding Rent panel shows water charges alongside rent
- [ ] Deposit charges stay excluded
- [ ] Water charge of KES 1,500 → visible in dashboard outstanding within 1 refresh
- [ ] Backend tests pass (D14.3 utility billing tests unaffected)
- [ ] Build passes
- [ ] Report which `charge_type` filters changed + how many occurrences

**Effort:** S/M (~1 hr)
**Dependencies:** none — no migration needed



**Files:**
- Backend model: `backend/app/models/unit.py` — add `status` + `is_frozen`
- Backend migration: new Alembic file (`down_revision = f7989751065b`)
- Backend service: `backend/app/services/billing_service.py` — skip frozen/blocked units in generate charges
- Backend schemas: `backend/app/schemas/rental.py` — UnitCreate/Update/Out include new fields
- Frontend: `frontend/src/features/units/Units.jsx` + `EditUnit.jsx` — status dropdown + freeze checkbox; filter dropdown includes new statuses
- `frontend/src/api/units.js` — pass new fields on update

**Steps:**
1. Add columns to Unit model:
   ```python
   status = Column(String, nullable=False, server_default='available')
   # values: available | blocked | under_repair
   is_frozen = Column(Boolean, nullable=False, server_default='false')
   ```
2. Alembic migration:
   ```python
   op.add_column('units', sa.Column('status', sa.String(), nullable=False, server_default='available'))
   op.add_column('units', sa.Column('is_frozen', sa.Boolean(), nullable=False, server_default='false'))
   ```
   Down: drop columns.
3. Billing service — `generate_monthly_charges` (grep for the function — charges.py or billing_service.py) — SKIP units where `status in ('blocked', 'under_repair')` OR `is_frozen = true`. Report which file.
4. EditUnit.jsx — add:
   - Status dropdown: Available / Blocked / Under repair
   - Freeze checkbox: "Freeze — exclude from billing"
5. Units.jsx — add new statuses to filter dropdown
6. Unit detail / list view — show status badge + frozen indicator

**Acceptance:**
- [ ] LANDLORD can set unit status via Edit Unit form
- [ ] Freeze flag can be toggled separately from status
- [ ] Blocked / under_repair / frozen units are excluded from generated rent charges
- [ ] Units filter dropdown includes new statuses
- [ ] Existing data: all units default to status="available", is_frozen=false
- [ ] Migration applies cleanly + downgrade works
- [ ] Backend tests pass
- [ ] Build passes

**Effort:** L (~2-3 hrs)
**Dependencies:** **MIGRATION — coordinate with Herman before deploy**

---

---

# Recommended order for Anne

1. **Item 12** (Batch D — **urgent live bug**) — 1 hr — outstanding views must include water charges before pilot users see them
2. **Item C** (Reports "Ended") — 15 min, lowest risk
3. **Item B** (Tenants filter) — 30 min, self-contained
4. **Item F** (Historical Import styling) — 30 min, self-contained
5. **Item A** (PageHeader) — 1-2 hrs, biggest wiring pass
6. **Items D + E together** (Payments filters + DateInput wiring) — 1.5-2 hrs
7. **Batch B: Item 1** (ExportMenu) — 3-4 hrs, biggest dependency
8. **Batch B: Item 3** (Leases export) — 15 min, reuses ExportMenu
9. **Batch B: Item 7** (CRUD deletes) — 2 hrs
10. **Batch C: Item 9** (Unit status + migration) — 2-3 hrs, plan with Herman first

**Report per item:** files changed · build result · test count · commit SHA.
**Do not push. Do not deploy. Herman deploys.**
