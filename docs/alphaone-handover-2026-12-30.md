# AlphaOne handover: Anne → Herman

**Date:** 30 Dec 2026
**Branch:** today's working branch, created from `mvp-v2` @ `9b2fb65` (your MUI changes). Pushed, not merged, not deployed.
**Follows:** `docs/alphaone-frontend-backlog-report-2026-12-29.md`

---

## 1. Read first: action needed on the server

### 1.1 Three new migrations, in this order
1. `b4e8c1d2a9f3`: unit status / freeze. This is from the 29 Dec work and was run locally only.
2. `c7d2e9a4b1f6`: unit block reason (`units.status_note`).
3. `d3a8f1c5e7b2`: organization notification email and the landlord email-alerts switch.

All three only add columns. Existing rows get safe defaults:
- unit status is `available`
- the note is empty
- landlord email alerts are on
- the notification email is empty

The backend entrypoint runs `alembic upgrade head` on start, so check that before running anything by hand. Take a backup first, as `DEPLOYMENT_RULES.md` D requires.

### 1.2 Security: live secrets in `.env.example`
- **`.env.example` holds what look like real secrets:** the WhatsApp access token and app secret, and both PII encryption keys (`PII_ENCRYPTION_KEY`, `PII_BLIND_INDEX_KEY`).
- **If that file is in GitHub, anyone who can see the repo has them.**
- **Please:**
  - replace the values in `.env.example` with placeholders
  - rotate the WhatsApp token and secret
- **Changing the PII keys needs care.** Tenant phone numbers, emails and IDs are encrypted with them, so they would have to be re-encrypted.
- **Related: `backend/tests/conftest.py` also hard-codes PII keys for tests.** Please confirm they are not the production keys.

### 1.3 Uploaded files open on localhost
- **The problem:** receipts and other uploads open at `http://localhost:8000/uploads/...` instead of the live site.
- **The cause:** `s3_service.py` builds each file link from `PUBLIC_API_URL`, and falls back to `http://localhost:8000` when it's missing. The server most likely doesn't set it.

**The fix has three parts:**

1. **New uploads.** Add one line to the server's `.env`. Use the backend's public address, the same value as `VITE_API_URL`:
   ```
   PUBLIC_API_URL=https://<backend address, same as VITE_API_URL>
   ```
   - `s3_service.py` now prints a warning at startup when this is missing.
   - It now reads the upload folder from the same `UPLOAD_DIR` setting that `main.py` uses.
   - Please also add `PUBLIC_API_URL=` to `.env.example`.
2. **Old uploads.** The new `frontend/src/utils/fileUrl.js` rewrites any `localhost/uploads/…` link to the `VITE_API_URL` address when a page shows it.
   - Links that are already correct don't change, so the database doesn't need touching.
   - This assumes `/uploads` is served at the `VITE_API_URL` address. If it's served somewhere else, tell me.
3. **Pages using it:**
   - Expense detail: receipts
   - Ticket detail: attachments
   - Edit tenant: ID documents
   - Profile: a tenant's own documents
   - Lease detail: signed leases
   - Conduct inspection: photos and move-in baseline photos. Removing a photo still sends the stored URL.

### 1.4 Optional setting
- `LANDLORD_EMAIL_ALERTS_ENABLED=false` in `.env` turns off the new landlord alert emails everywhere (§2.7).
- It defaults to on, so nothing needs adding to keep them on.

---

## 2. What changed today

### 2.1 Property page can be edited
- **Edit button:** landlords get an "Edit property" button, next to Delete, that opens the existing edit page.
- **Optional Deposits card:** shows on/off pills for the four `offers_*_deposit` switches, with a "Change" link.
- **Breadcrumb:** the edit page gets one (Properties > property name > Edit).
- **Files:** `PropertyDetail.jsx`, `EditProperty.jsx`

### 2.2 Settings pages
- **"Reset to Defaults" now fits its button.** The shared `.btn-sm` width was cutting it off, so the button now sets its own width inline.
- **Breadcrumb headers:** the Checklist, Expense Categories and Vendors pages get them. The Settings link follows the role (`/owner` or `/finance`).
- **Files:** `ChecklistTemplate.jsx`, `ExpenseCategoriesSettings.jsx`, `VendorsSettings.jsx`

### 2.3 Category dropdown flicker (likely fix, not yet confirmed)
- **Likely cause:** the navbar clock repainted every second under the long native dropdown on Record New Expense.
- **The change:** the clock now pauses while a dropdown has focus and catches up when focus leaves.
- **If the Category list still flickers, it needs another look.**
- **File:** `Navbar.jsx`

### 2.4 Upload links
- See §1.3.
- **Files:** `s3_service.py` and `utils/fileUrl.js` (new), plus `ExpenseDetail.jsx`, `TicketDetail.jsx`, `EditTenant.jsx`, `Profile.jsx`, `LeaseDetail.jsx` and `ConductInspection.jsx`.

### 2.5 Reports
- **CSV export:** your MUI `ExportMenu` now has a **CSV (.csv)** option between Excel and PDF, so every Export menu offers CSV.
  - The new `exportCsv()` in `utils/exportTable.js` quotes fields properly and adds a byte-order mark (BOM), so Excel opens it correctly.
  - The separate **Download CSV** button on Reports is removed, since it did the same job.
- **Report dropdown:** the Rent Roll, Collection, Vendor and Profitability buttons are replaced by a **Report** dropdown, the first item in `ReportFilters`.
  - Lease Status and Tenant Search only show for Rent Roll.
  - Switching away from Rent Roll clears them.
- **Date filters:**
  - From/To dates (your `DateInput`) now show for every report, and each limits the other's range.
  - Rent Roll now accepts dates too. The backend keeps leases that overlap the range (`_filter_period` in `expense_reports.py`).
  - Your `DateInput` already shows the label, so the duplicate labels outside it are removed.
- **Files:** `ExportMenu.jsx`, `exportTable.js`, `Reports.jsx`, `ReportFilters.jsx`, `expense_reports.py`, `test_rent_roll_ended.py` (adds `test_rent_roll_date_range`)
- **For you to decide:** `DateInput` shows **MM/DD/YYYY**. Kenyan users expect DD/MM/YYYY. Changing it is a one-line change in your component.

### 2.6 Blocked units (**migration `c7d2e9a4b1f6`**)
- **Block a unit with a reason:** a landlord can set a unit to Blocked or Under repair with an optional reason, for example "Construction until March". The reason is up to 200 characters, and it's cleared automatically when the unit goes back to Available.
- **No tenant can be added to a blocked unit:**

  | Where | What happens |
  |---|---|
  | Create Lease | Blocked units show greyed out with their reason and can't be picked; the API also refuses them (400). |
  | Lease transfer | Same as Create Lease. |
  | Bulk tenant upload | Rows that would move a tenant in now are rejected. Rows for past leases (ended or terminated) are still accepted. |

- **Where the reason shows:**
  - next to the status badge on the Units list
  - on the unit page, with "Can't take a new tenant"
  - in a new "Status reason" column in the export
- **The check is in one shared place:** `unit_block_reason()` in the new `services/unit_availability.py`.
- **Files:**
  - new: migration `c7d2e9a4b1f6`, `unit_availability.py`, `test_blocked_units.py` (4 tests)
  - changed: `models/unit.py`, `schemas/rental.py`, `routes/units.py`, `routes/leases.py`, `bulk_upload_service.py`, `EditUnit.jsx`, `Units.jsx`, `UnitDetail.jsx`, `CreateLease.jsx`, `LeaseDetail.jsx`
- **Gap:** the transfer refusal has no test yet.

### 2.7 Landlord email alerts (**migration `d3a8f1c5e7b2`**)
- **What it does:** every alert that lands in a landlord's bell is now also emailed to the landlord's sign-up email.
- **Organization copy:** a landlord can add an optional **organization notification email** (for example `info@company.co.ke`) that gets a copy of the same alerts.
- **Settings:** a new Settings tile, **Notifications** (`/owner/settings/notifications`), has:
  - an on/off switch for the landlord's own emails (on by default)
  - the optional organization email
  - The new routes are `GET` and `PUT` `/organizations/notification-settings`. They are landlord-only and write to the audit log.
- **How it hooks in without changing the current setup:**
  - `services/landlord_email_alerts.py` listens to SQLAlchemy session events. It notes new `Notification` rows on flush, then after the commit emails the ones that went to a landlord. This runs on a small background thread with its own DB session.
  - Rolled-back alerts are never emailed.
  - No existing notification or messaging code was edited.
  - It uses the same sender (`EMAIL_FROM` through Resend).
  - Property managers, finance users and tenants get exactly what they got before.
  - Email errors are logged and never break the action that created the alert.
  - The organization copy is sent once per alert, even when several landlords get it.
  - **The hook is switched on by importing the module, which `routes/organizations.py` does.** Keep that import if you refactor.
- **Worth knowing:** today the only bell alerts landlords get are for **new tickets** (`notification_service.notify_ticket_created`).
  - So for now these emails are new-ticket emails.
  - Any landlord bell alert added later is emailed automatically.
- **Files:**
  - new: migration `d3a8f1c5e7b2`, `landlord_email_alerts.py`, `test_landlord_email_alerts.py` (6 tests), `NotificationSettings.jsx`
  - changed: `models/organization.py`, `schemas/organization.py`, `routes/organizations.py`, `api/organizations.js`, `Settings.jsx`, `AppRoutes.jsx`

### 2.8 Show password on invite sign-up
- **Invite page:** property managers, finance users and tenants accepting an invite can now show the password while typing, the same as landlords.
- **Shared field:** the toggle is now an eye icon inside the field, in a shared `components/auth/PasswordField.jsx`. The landlord page uses it too, replacing its "Show / Hide" link.
- **Files:** `PasswordField.jsx` (new), `RegisterInvite.jsx`, `Register.jsx`

### 2.9 Agent testing guide
- **New `docs/TESTING.md`:** a review of how tests run today, plus the standard steps agents follow:
  - the test run and test gate
  - how to read results against the baseline
  - how to write tests
  - the report format
- **What the review found:**
  - None of `AGENT.md`, `DEPLOYMENT_RULES.md` or `DEPLOYMENT_AGENT.md` explains how to run tests, and none requires a test run before deploying.
  - Tests build tables on SQLite without Alembic, so migrations are never tested.
  - pytest isn't in the backend image.
  - `DEPLOYMENT_AGENT.md` cites `AGENT.md` sections (23, 24, 25, 40) that don't exist.
  - Parts of `AGENT.md` are out of date: SendGrid instead of Resend, `main` instead of `mvp-v2`, S3 instead of local uploads, and the old migrations path.

---

## 3. Tests and build

- **Tests added today:**
  - `test_rent_roll_date_range`
  - `test_blocked_units.py` (4)
  - `test_landlord_email_alerts.py` (6)
- **Known failures, unchanged:** the **9 stale dashboard "Collected" tests** (`test_dashboard_collected_rent.py`). Your `_monthly_rent_history` now counts all receipts as collected, and the tests still expect rent only. Please fix the tests, or tell me which behaviour is right.
- **Not covered by tests:**
  - the migrations themselves (SQLite `create_all`)
  - the transfer refusal on a blocked unit
  - real email delivery
  - the flicker fix
- **pytest has to be installed in the container after each rebuild:** `docker compose exec backend pip install pytest`.

---

## 4. For you to decide or do

| # | Item | Notes |
|---|---|---|
| 1 | Run the 3 migrations on the server | §1.1, after a backup |
| 2 | Set `PUBLIC_API_URL` and add it to `.env.example` | §1.3; then open a newly uploaded receipt to check |
| 3 | Clean `.env.example` and rotate the WhatsApp credentials | §1.2 |
| 4 | Fix the 9 dashboard tests | §3 |
| 5 | `DateInput` format DD/MM/YYYY? | §2.5 |
| 6 | Add `pytest` to a dev requirements file | §3; `docs/TESTING.md` §2.9 |
| 7 | More landlord bell alerts (payment received, lease ending, tenant moved out, expense recorded)? | They would be emailed automatically (§2.7) |
| 8 | Optional: rewrite old `localhost` upload links in the database | Not needed thanks to `fileUrl()`. Tables: expense attachments, tenant documents, lease `signed_lease_urls`, ticket attachments, inspection item `photo_urls` |
| 9 | Update `AGENT.md` and the section numbers in `DEPLOYMENT_AGENT.md` | `docs/TESTING.md` §1.3 |
