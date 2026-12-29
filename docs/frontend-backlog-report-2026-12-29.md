# Frontend backlog report: Anne → Herman

**Date:** 29 Dec 2026
**Branch:** `fix/outstanding-all-charges` (pushed, not merged, not deployed)
**Based on:** `mvp-v2` = `deploy/deployment` @ `e57951c`
**Covers:** every item in `docs/FRONTEND_BACKLOG_2026-12-25.md` (Batches A, B, C and D)

---

## 1. Status at a glance

| Batch | Item | Commit(s) | Status |
|---|---|---|---|
| D | 12: outstanding includes all charge types | `5e748d1` | Done |
| A | C: Reports "Ended" status | `ac3d332`, `361e56a` | Done |
| A | B: Tenants Current/Previous filter | `ac3d332` | Done |
| A | F: Historical Import styling | `76a042f` | Done |
| A | A: PageHeader breadcrumbs | `82e00f4`, `a8c529c`, `b5f13ef` | Done (Dashboard page left as is, see §4) |
| A | D + E: Payments filters + DateInput | `23ccfae`, `0f853ad` | Done |
| B | 1: Excel + PDF export | `ef3cb19`, `361e56a` | Done |
| B | 3: Leases export | `ef3cb19` | Done |
| B | 7: Delete properties / units / tenants | `4c97603` | Done |
| C | 9: Unit status + freeze (**migration**) | `88b388d`, `563d6cf` | Done; migration run locally only |

**Build:** `npm run build` passes. Only warning: the JS bundle is over 500 kB, mostly from the new export libraries.

**Tests:**
- **Starting point:** on a fresh pull of `e57951c`, the suite was 225 passed and 11 failed.
- **Last run I saw** (commit `88b388d`): 241 passed and 12 failed. Three of those were utility-billing tests that my Item 9 change broke; `563d6cf` fixes them.
- **Expected now:** 244 passed and 9 failed. The fixed run was pushed but its result wasn't sent back to me.
- **The 9 failures were already failing before my work:** they are stale dashboard tests (§3).

---

## 2. What changed, per item

### Item 12: outstanding views (`5e748d1`)
- **Your newer code already counted water and the other utilities.** The real remaining problem was that unpaid **deposits** were being counted as outstanding.
- **Per the backlog, deposits are now left out** of the outstanding balance, the unpaid count, the overdue count, total charged, and `GET /charges/?status=outstanding`.
- **Charges with no type are treated as rent and still count.** A plain `!= "deposit"` filter would have dropped them in SQL.
- **Files:** `dashboard_service.py` (4 filters plus the scoped unpaid count), `charges.py` (1 filter), and the `DashboardContent.jsx` wording ("overdue", "Nothing outstanding").
- **Tests:** `test_outstanding_matches_reported_full_dataset` is updated to the new rule; the rent-only test is rewritten as `test_charges_outstanding_includes_utilities_not_deposits`; `test_water_charge_in_outstanding_balance` is new.
- **This changes the result of one of your tests:** your `test_outstanding_matches_reported_full_dataset` expected deposits to be included. I followed the backlog over that test.

### Item C: Reports "Ended" (`ac3d332`, `361e56a`)
- **The rent roll now returns `ended` leases.**
- **The Lease Status filter never worked before.** The frontend always sent `status`, but the route ignored it. `rent_roll` and `rent_roll_csv` now filter on it.
- **`RentRollTable` fix:** it read `row.start_date`, which the API never sends, so the date always showed "-". It now shows `lease_period`.

### Item B: Tenants filter (`ac3d332`)
- All / Current / Previous, using `has_active_lease`. It combines with the search and resets to page 1.

### Item F: Historical Import styling (`76a042f`, plus `23ccfae` for the date)
- **Styling only:** state, handlers and API calls are unchanged.
- **The panel now matches the other bulk upload panels:** an "Upload Here" button, `.properties-table`, and `.success-banner`.

### Item A: breadcrumbs (`82e00f4`, `a8c529c`, `b5f13ef`)
- **On every list and detail page** in the backlog. `EditTenant.jsx` is the tenant detail page, since there is no `TenantDetail.jsx`. Edit Unit has one too.
- **Two fixes to `PageHeader`, with the same props:**
  - The Dashboard crumb now links to the user's own section (`/owner`, `/finance`, `/manager`, `/tenant`) instead of always `/owner`.
  - There's no stray `>` when the page passes no crumbs.
- **Payment Review was crashing:** `Reconciliation.jsx` used `STATUS_TABS`, which was never defined, so the page crashed on open. It's now defined (pending / applied / rejected / all).

### Items D + E: filters and DateInput (`23ccfae`, `0f853ad`)
- **Payments, Billing and Activity History are filtered on the server.** These lists are paginated, so the backlog's browser-side filtering would only have searched the visible page.
- **New query params (additive):**
  - `GET /payments/`: `payment_method`, `payment_type`, `from_date`, `to_date`
  - `GET /charges/`: `from_date`, `to_date` (on the due date)
  - `GET /audit/`: `from_date`, `to_date` (whole days, UTC)
- **Expenses and Tickets** filter in the browser, because they load their full list.
- **`DateInput`** now passes extra props such as `disabled` and `id` through to the input.
- **Tests:** `test_payment_charge_filters.py` and `test_audit_date_filter.py`.

### Items 1 + 3: export (`ef3cb19`, `361e56a`)
- **New code:** `components/ExportMenu.jsx` and `utils/exportTable.js`, using the new npm packages `xlsx`, `jspdf` and `jspdf-autotable`.
- **Where it appears:** Properties, Units, Tenants, Leases, Expired Leases, Payments, Billing, Tickets, Expenses, Activity History, Payment Review and Reports.
- **Paginated lists (Payments, Billing, History, Rent Roll)** fetch every row that matches the filters, not just the visible page.
- **Output:** Excel keeps numbers as numbers; PDFs are A4, and landscape when there are more than 6 columns.
- **`npm audit` may flag `xlsx`.** The advisory is about *parsing* untrusted files; we only write files.

### Item 7: deletes (`4c97603`)
- **New `DELETE /properties/{id}`, landlord only.** It refuses a property that still has units ("Delete its units first"). Manager and finance assignments are removed along with the property.
- **The unit and tenant deletes are stricter than before.** They now refuse **any lease history**, not only an active lease, because deleting would take leases, charges and payments with it or fail with a 500.
- **Leftover links get a 400 instead of a 500:** if something else is still linked (expenses, tickets, payments), the IntegrityError is caught and returned as a clear 400.
- **Buttons:** on the Property, Unit and Tenant pages, landlord only, with a confirm prompt.
- **Tests:** `test_crud_deletes.py` (6 tests).

### Item 9: unit status + freeze (`88b388d`, `563d6cf`)
- **Migration `b4e8c1d2a9f3`** (down revision `f7989751065b`) adds two columns:
  - `units.status` (default `available`)
  - `units.is_frozen` (default false)
- **Locally,** upgrade → downgrade → upgrade all ran clean.
- **Billing:** `generate-monthly` skips leases on blocked, under-repair or frozen units, and the response gains an `excluded` count. A lease whose unit row is missing is still billed (`563d6cf`).
- **UI:**
  - Edit Unit gets a status dropdown and a freeze checkbox.
  - The Units list gets new filter options, badges and export columns.
  - Unit detail shows the status and whether the unit is billed.
- **Tests:** `test_unit_status.py` (4 tests).

---

## 3. For you to fix or decide

1. **The 9 failing dashboard tests come from your "Collected" change** (`155a484` / `97584f8`).
   - **What the code does:** `_monthly_rent_history` sets `"collected"` to total receipts (rent + deposits + other).
   - **What the tests expect:** rent only.
   - **Why it matters to users:** `collected_this_month` and `rent_collected_period` both include deposits. The **Paid · This Month** card subtitle says "rent KES 17,300" when only 5,000 was rent.
   - **Your call:** fix the code or update the 9 tests. I didn't touch it.
2. **Item 9 migration on the server:** it needs your go-ahead per the backlog. Remember to run `npm install` for the export packages on deploy.
3. **Other places create rent charges outside the monthly run,** so they don't apply the freeze:
   - `inspections.py:552`
   - `historical_import_service.py:961`

   They look like one-off charges (move-out and history), so I left them alone. Confirm that's what you want.
4. **Blocked and under-repair units still show as "vacant".** So they can be picked when creating a lease or transferring a tenant. Should they be off-limits?
5. **The Dashboard page header was left as it is.** It has a greeting and a "Viewing" label that `PageHeader` has no room for.
6. **Optional rename from the backlog:** the panel is now called "Outstanding Rent and Charges". Rename it further only if you want to.

---

## 4. Merge notes
- **All work is on one branch, in 13 commits.** You can merge it whole or cherry-pick.
- **Files from Anne's own earlier work that changed:**
  - `HistoricalImportPanel.jsx`: styling only.
  - `payment_batch*` and `payment_reconciliation_service.py`: unchanged by this backlog.
- **No changes to `billing_service` settlement logic.**
