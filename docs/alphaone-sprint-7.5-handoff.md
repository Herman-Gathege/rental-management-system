# AlphaOne Sprint 7.5 handoff

> **Historical status note (added 4 Dec 2026):** This handoff describes the original
> Sprint 7.5 build state (A–D built, E–F deferred, nothing tested). It is preserved
> as a historical record. Subsequent work completed the remaining groups, fixed a
> production dashboard defect (missing imports in `DashboardContent.jsx`), and added
> automated tests. See `DELIVERY_PROGRESS.md` for the current, verified status. Do not
> read this file as the current completion state.

**From:** Anne Waithaka
**To:** Herman Gathege
**Date:** 2 December 2026

Four of the six items in the Saturday delivery plan are built: A, B, C and D. E and F are deferred. All the work is on branch `sprint-7.5-payment-upload-ux`, cut from `deployment`. Nothing is merged or deployed.

> **None of this has been tested.** Nothing in this branch has been run against the AlphaOne app, its database, or a browser. The only checks done were static: the Python files compile, the JS/JSX files pass a syntax check, and the date, phone, amount and rent-charge-month logic in A was exercised in isolation. Everything needs testing before review (section 6).

> **WhatsApp is not part of this branch.** The WhatsApp work is separate and still to be done (section 5).

---

## 1. Branch

| | |
|---|---|
| Branch | `sprint-7.5-payment-upload-ux` |
| Based on | `deployment` at `a0f16e2` (merge of PR #9, `final-mvp1`) |
| Migrations | None. No schema changes in this sprint. |

Before reviewing, confirm the branch contains every file listed in section 2 ("Files changed"). The work was pushed in several commits: C first, then B, A and the tenant-preview change.

```bash
git fetch origin
git checkout sprint-7.5-payment-upload-ux
git pull
docker compose build backend && docker compose up -d backend
cd frontend && npm install
```

---

## 2. What's done

### C. Payment upload feedback and rent/deposit allocation

**Batch Payments**
- **Download failed rows.** In the preview, unmatched, no-lease, duplicate, unreadable and deposit-not-covered rows can be downloaded as a CSV. For CSV uploads it keeps the original columns and adds an `Error` column, so the file can be fixed and re-uploaded.
- **Download skipped rows** after commit, for rows the server rejected.
- **Total processed.** The commit result now shows the total KES recorded.

**Record Payment** (manual payments)
- **First-payment guard.** When the selected lease has an unpaid deposit, or no deposit configured at all, a warning box appears. The Record button stays disabled until the user ticks "I've chosen the right payment type".
- This is meant to stop a deposit being silently recorded as rent, which is the misallocation the landlord reported.
- Leases whose deposit is already settled behave as before.

### D. Upload confirmation summaries

This was folded into B and C. Every upload result shows imported, skipped and total counts, a reason for each failed row, and a download button for failed rows. Batch Payments also shows the total amount processed.

### B. Preview before bulk uploads (Properties, Units and Tenants)

- **New endpoints:** `POST /bulk-uploads/properties/preview` and `POST /bulk-uploads/units/preview`. They validate the file and write nothing. Tenants already had `POST /bulk-uploads/tenants/preview`.
- **One shared panel for all three.** Properties, Units and Tenants now behave the same way:
  - The preview is **required**. Confirm & Upload is disabled until the current file has been previewed and has at least one ready row. The button shows the count, e.g. "Confirm & Upload 12".
  - A table shows each row as READY or ERROR, with the reason.
  - Picking a different file clears the old preview.
  - A **Clear** button resets the file, the preview and the results.
  - A "Download error rows" button exports the rows with errors.
- **Create-only, as agreed.** Rows that already exist show as errors and are never updated.
- **Shared validators.** For properties and units, the preview and the real import use the same per-row validator, so they can't disagree.
- The old tenant-only upload panel has been removed.

### A. Historical data import

This adds a fourth card on the Bulk Upload page. It imports past tenants, dated leases, rent charges, deposits and payments from an Excel template.

**Flow:** download the Excel template → set the cut-off date (default 30 Nov 2026) → upload the .xlsx → Preview → fix all errors → tick the confirmation → Import → reconciliation report.

**Template:** one `.xlsx` with three sheets.
- **Instructions:** the rules and examples.
- **Leases:** one row per tenancy, with columns `lease_ref, tenant_name, phone, email, property_name, unit, start_date, end_date, rent_amount, deposit_amount, billing_day`.
- **Payments:** one row per payment, with columns `lease_ref, payment_date, amount, payment_type, payment_method, reference`.

It is Excel only, with no CSV option. The import needs two linked sheets, which a CSV can't hold.

**Behaviour:**
- **Properties and units must already exist.** They are matched by name and never created.
- **Tenants are matched by phone in any format** (0712…, 254712…, +254712…). An existing tenant is reused. A new person is created once, even if they appear on several lease rows.
- **Each tenancy is its own lease.** A lease that ends on or before the cut-off is saved as `ended`. A lease with a blank end date is saved as `active`.
- **Rows that match an existing lease** (same unit, tenant and start date) have history added to that lease instead of creating a duplicate. This is how current tenants get their back-history.
- **Overlapping leases on the same unit are rejected**, whether the overlap is within the file or with a lease already in AlphaOne.
- **Rent charges are generated** for each billing month from move-in up to the lease end or the cut-off, whichever is earlier. Months that already have a rent charge are skipped. New leases also get a deposit charge.
- **`payment_type` must be `rent` or `deposit`.** A blank is an error and is never guessed. A deposit payment on a lease with no deposit is also an error.
- **Duplicate payments are skipped.** They are matched by reference, or by lease + date + amount + type when there is no reference.
- **All-or-nothing.** The commit re-validates on the server and refuses if any row has an error. It runs in one transaction.
- **No WhatsApp or email is sent.** Settlement is recomputed for each lease, and one audit-log entry is written per import.
- **Reconciliation table** after import, for each lease: rent charged, rent paid, arrears, credit, deposit required and deposit paid. It can be downloaded as a CSV.

### Files changed

| File | Item | Change |
|---|---|---|
| `frontend/src/utils/csvExport.js` | C | New. Builds and parses CSVs and exports failed rows. |
| `frontend/src/features/payments/BatchPayments.jsx` | C, D | Failed-row downloads, total processed |
| `frontend/src/features/payments/RecordPayment.jsx` | C | First-payment allocation guard |
| `frontend/src/features/bulk-upload/BulkUpload.jsx` | B, C, D, A | One shared preview panel for all three uploads, downloads, historical card |
| `frontend/src/features/bulk-upload/HistoricalImportPanel.jsx` | A | New. Historical import screen. |
| `frontend/src/api/bulkUploads.js` | B, A | Preview and historical API calls |
| `backend/app/services/bulk_upload_service.py` | B | Property and unit previews, shared validators |
| `backend/app/services/historical_import_service.py` | A | New. Parses, validates, imports, reconciles, builds the template. |
| `backend/app/api/routes/bulk_uploads.py` | B, A | 2 preview routes and 3 historical routes |

**New endpoints.** All are landlord-only and sit under `/bulk-uploads`:
- `POST /properties/preview`
- `POST /units/preview`
- `GET /historical/template.xlsx`
- `POST /historical/preview` (file + `cutoff_date`)
- `POST /historical/commit` (file + `cutoff_date`)

---

## 3. Not covered, and why

| Item | Status | Why | What it needs |
|---|---|---|---|
| **E. Money as top-level nav** | Deferred | The live sidebar on alphaone.africa shows section headers (Overview, Portfolio, People, Money, Support). A search of `frontend/src` on `deployment`, and of `Sidebar.jsx` and `navigation.js` on `uxui-polish` and `final-mvp1`, found no code that renders those headers. We don't yet know which code produces the live sidebar, so changing the navigation on `deployment` could change it in ways that don't match what's live. | Identify the code behind the live sidebar. After that, the change is to move the Money section second, right after Overview. |
| **F. Session timeout** | Deferred | Anne doesn't have access to the production environment values, so the cause couldn't be diagnosed. On `deployment`, `client.js` already has a single-flight refresh and `/auth/refresh` exists. | The production value of `ACCESS_TOKEN_EXPIRE_MINUTES`, and when the landlord gets logged out (a fixed interval, random times, or after closing the tab). |
| **A: undo a finished import** | Not built | It needs an import-batch table, which means a migration. The import is all-or-nothing and safe to re-upload, but reversing a finished import is manual. | An `import_batches` table that records the created record IDs, plus a rollback endpoint. |
| **A: proration** | Not implemented | No rule has been agreed. The move-in month is charged in full and flagged in the preview. | A product decision on proration. |
| **A: opening-balance adjustments** | Not built | Balances come only from the generated charges and the imported payments. There's no separate adjustment mechanism. | Only needed if the landlord's balances don't reconcile. |
| **Payment batch: XLSX failed-row export** | Fallback format | Re-reading an XLSX file in the browser needs an extra library. For XLSX uploads the export has only Row, Identifier and Error columns. | Add SheetJS if landlords ask for it. |
| **Automated tests** | None written for this sprint | See section 4. | See section 4. |

---

## 4. Tests

No automated tests were added for this sprint.

There is a backend test suite from earlier WhatsApp payment work. According to its handoff report, it lives in `backend/tests/services/` and had 54 passing tests on the `batch-uplods` branch. We haven't checked whether those tests are on this branch or whether they still pass.

It's up to you whether to add tests. If you do, the cases that matter most for A come from the delivery brief:
- One unit with tenant A, then B, then C, each keeping their own charges and payments.
- A former tenant's arrears or credit never touching the current tenant.
- Rent payments never settling deposit charges, and the reverse.
- Re-uploading the same file creating nothing new.
- A file with any error rows writing nothing.
- No notifications sent during an import.

---

## 5. WhatsApp (separate work, not in this branch)

None of the changes above touch WhatsApp. That work is still to do. Its current state:
- **Webhook URL fixed.** The Meta webhook callback URL was pointing at an ngrok tunnel. It now points at `https://api.alphaone.africa/webhooks/whatsapp`, and the `messages` field is subscribed.
- **App still in Development mode.** Meta's webhook page says no real messages are delivered while the app is unpublished. Real tenant messages won't reach the backend until business verification is done and the app goes Live.
- **Template approval.** The `payment_evidence_received` template needs Meta approval (Utility category) before tenants will get the auto-reply.

---

## 6. Before review and release

**Functional checks.** Use test data in your own environment.

C, Batch Payments and Record Payment:
- [ ] Preview a statement CSV that has some bad rows. "Download N failed rows" should export those rows with an Error column.
- [ ] Commit a batch. The result should show the total KES processed, and skipped rows should be downloadable.
- [ ] In Record Payment, pick a lease with an unpaid deposit, then a lease with no deposit set. The warning should show and Record should stay disabled until it's ticked.
- [ ] Pick a lease whose deposit is settled. No warning should show.

B, bulk uploads:
- [ ] For Properties, Units and Tenants, Confirm & Upload is disabled until you preview.
- [ ] The preview shows READY and ERROR rows with reasons.
- [ ] Only the ready rows get created.
- [ ] Picking a new file clears the preview.
- [ ] Clear resets everything.

A, historical import:
- [ ] The template downloads with Instructions, Leases and Payments sheets.
- [ ] Use a unit with two former tenants and one current tenant. Each period becomes its own lease, the former leases are `ended`, and the current lease is untouched or has history added.
- [ ] The preview counts match the file: leases, new or reused tenants, rent charges, payments.
- [ ] After import, the reconciliation totals match the source figures.
- [ ] Uploading the same file again reports nothing new to import.
- [ ] A file with errors shows them and keeps Import disabled. The errors to test:
  - an overlapping lease
  - an unknown unit
  - a blank `payment_type`
  - an unknown `lease_ref`
  - a duplicate reference
- [ ] No WhatsApp or email is sent during an import.

**Before production:**
- [ ] The landlord's real data is put into the template and imported in a non-production environment first.
- [ ] The reconciliation totals are compared with the landlord's records.
- [ ] The landlord signs off the balances.
- [ ] A production database backup is taken before the import.
- [ ] The PR from `sprint-7.5-payment-upload-ux` into `deployment` is reviewed and merged.

**Still to get from the landlord:**
- Do their records list individual payments, or only monthly totals?
- Are their M-Pesa or bank references reliable enough to catch duplicates?
- Who approves the final imported balances?

---

## 7. Decisions made for A

You agreed these on 2 Dec 2026:
1. **Our own template**, not the landlord's raw workbook.
2. **Rent charges are generated from the lease terms** and shown in the preview before import.
3. **The cut-off is 30 Nov 2026**, so December 2026 is the first live billing month. The cut-off is a date field on the import screen.
4. **An existing tenant with the same phone is reused**, never duplicated.

These were set during the build because nothing had been agreed. Change any of them if you disagree:
- **No proration.** The move-in month is charged in full.
- **Billing-day rule.** A month is charged if its billing day falls on or before the lease end. The move-in month is always charged.
- **Default payment method is `mpesa`** when the column is blank.
- **Ended historical leases get no move-in inspection.** New active leases do.
- **Back-history for an existing lease** uses the rent from the file and doesn't touch the lease's deposit charge.
- **Payment date warning.** A payment dated well outside its lease period is a warning, not an error.
