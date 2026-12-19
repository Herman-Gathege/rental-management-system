# AlphaOne — January Pilot Sprint: Corrections, Transfers & Deposits

## Goal context

- Current readiness is about 30%. Target is 80–90% by January.
- Two official landlords join in January. They are described as "order freaks" — the system must meet their standards.
- Two developers only: Herman and Anne. Every task below must be testable by one person in a single session.
- UX/UI leads the redesign. Do not rebuild AlphaOne — redesign the flows around real user journeys.
- No filler. Short, dense, testable task bundles. Each bundle is one commit-sized unit of value and one PR by one developer.
- Feedback from the two pilot landlords must be possible within weeks, not months, so bundles ship incrementally and in order.

## How to use this backlog

- Work the bundles in order: 1, then 2, then 3, then 4. Bundle 4 depends on Bundle 3.
- Each bundle has the same four parts: Current state, What to do, How to test, Depends on.
- A bundle is done only when every "How to test" check passes in the running app.
- If a bundle needs two PRs, split it — but never more than three bundles per PR group.

---

## Bundle 1 — Edit an existing transaction ✅ (shipped 2026-12-11)

Correct a transaction (payment, charge, or expense) that was recorded wrong, before a statement goes out. Only Finance and Landlord users may do this. Every edit writes a standard activity-log entry the landlord already reads, so the correction is visible and auditable.

### Current state

Payments and charges can be created and listed, but neither has an edit endpoint or an edit action in the UI. Expenses already have an edit endpoint and an edit screen. Creating a payment already writes an activity-log entry, so the edit event reuses that same log. Payment creation currently has no role gate; the Finance + Landlord gate in this bundle is new.

### What to do

1. Add an edit endpoint for payments, and one for charges, following the existing expense edit pattern.
2. Gate both endpoints to Finance and Landlord roles only. Return a clear "not allowed" error for every other role.
3. On save, write an activity-log entry with the old and new values, using the same log the landlord already reads.
4. Re-run the lease settlement after the edit, exactly as payment creation does today, so balances and charge statuses stay correct.
5. Add an Edit action on each transaction row in Payment History and in Billing & Charges. Show it only to Finance and Landlord users.
6. Open a confirmation dialog before saving any edit. The dialog shows what changed (old value → new value) and requires an explicit Confirm.
7. After a successful edit, refresh the row in place and show a short success message.

### How to test

- As Finance: edit a payment amount; the tenant balance and charge status update correctly.
- As Landlord: edit a charge amount; the new amount shows in Billing & Charges.
- As any other role (e.g. Property Manager or Tenant): the Edit action is not offered, and calling the endpoint directly is rejected.
- Cancel at the confirmation dialog: nothing changes, and no activity-log entry appears.
- After a confirmed edit: the landlord's activity log shows who edited, what changed, old and new values.
- Edit an expense: the existing expense edit flow still works unchanged.

### Depends on

- Blocks: nothing. Can ship first.
**Shipped:** commit 65434fb, deployed to production 2026-12-11

---

## Bundle 2 — Transfer a tenant between units ✅ (shipped)

Move a tenant from one unit to another (A1 → A2) without ending the tenancy. The tenant keeps one identity, one balance, and one deposit. Both units keep a visible lease history, and the transfer itself is recorded as an auditable event.

### Current state

There is no transfer action. The only way to move a tenant today is to end the tenancy and start a new lease — and ending a lease first requires a signed move-out inspection. Editing a lease cannot change its unit. The workaround loses the connection between the old and new units, so history ends up in two places with no link between them.

### What to do

1. Add a "Transfer unit" action on the active tenant/lease record.
2. The action opens a dialog listing vacant units in the same property (and, if allowed, other properties of the same landlord).
3. Add one backend endpoint that does the whole move atomically: close the old lease context, open the new lease context on the target unit, same tenant. Either all of it happens or none of it does.
4. Carry the deposit over: the new lease inherits the old lease's deposit amount and deposit status. Do not create a second deposit charge.
5. Carry the balance over: outstanding rent balance and any credit move with the tenant, unchanged. No money is gained or lost in the transfer.
6. Reject the transfer if the target unit already has an active lease.
7. Write an activity-log entry recording tenant, old unit, new unit, and date of transfer.
8. On success, redirect the user to the new unit's page.

### How to test

- Transfer a tenant from A1 to A2: the tenant record shows the new unit, and the tenant's balance is identical before and after.
- Open the old unit (A1): the ended lease and its history are still visible there.
- Open the new unit (A2): the new lease is visible, with the same tenant, deposit amount, and deposit status as before.
- There is exactly one tenant record for the person — no duplicate tenant was created.
- The old unit shows no active/orphaned lease for that tenant, and the target unit cannot be double-booked.
- The activity log shows the transfer event: tenant name, A1 → A2, date, and who performed it.

### Depends on

- Depends on: nothing in this sprint. Blocks: nothing.
**Shipped:** commit a5a5e62, deployed to production

---

## Bundle 3 — Optional charge-type deposits on lease creation ✅ (shipped)

Some landlords charge separate deposits for water, garbage, electricity, and service charge. Others charge none of these. The mandatory base deposit stays exactly as it is today. On top of it, lease creation gains optional deposit fields that a landlord fills only when they apply.

### Current state

A lease has one deposit field, `deposit_amount`. It is stored as optional with a default of 0, the lease form does not require it, and on creation exactly one deposit charge is created when the amount is above zero. There are no water, garbage, electricity, or service-charge deposit fields anywhere, and the lease edit form cannot change the deposit at all today.

### What to do

1. Add four optional fields to the lease: water deposit, garbage deposit, electricity deposit, service-charge deposit. All default to blank/zero.
2. These fields are per-property or per-landlord configurable, never global: a landlord who does not charge them never sees them enforced, and one who does sees them offered on their leases.
3. On the lease-creation form, show the four fields in a clearly marked "Optional deposits" section. Leave the mandatory base deposit field marked as required, as today.
4. Validation: the mandatory base deposit still blocks submission when empty. Optional fields may be left blank, or filled with an amount above zero. Negative amounts are rejected with a clear message.
5. Water deposit basis: per-unit rate × consumption basis, as entered for that unit. Record the entered rate and basis on the lease so the amount can be explained later.
6. Charge generation: for each optional field the landlord fills, create its own deposit charge on the new lease, separate from rent and from the base deposit. Blank fields create no charge — the system then behaves exactly as today.
7. Edit path: on an existing lease, allow editing these deposit fields the same way. Changing a filled optional amount updates its charge; clearing a field removes its charge only if nothing has been paid against it yet.
8. Every deposit change writes an activity-log entry, as lease changes do today.

### How to test

- Create a lease with only the mandatory base deposit: works exactly as today, one base deposit charge, no others.
- Create a lease with the water deposit filled: a separate water deposit charge appears on the lease, labelled as water.
- Fill garbage, electricity, and service charge deposit fields: each adds its own charge; the base deposit charge is unchanged.
- Leave all optional fields blank: no optional charges are created, and the lease behaves exactly as before this bundle.
- Submit a lease with the base deposit empty: submission is blocked with a clear message, even if optional fields are filled.
- Edit an existing lease: raise a filled optional deposit and confirm its charge updates; clear an unpaid optional deposit and confirm its charge is removed; a different landlord's configuration is unaffected.

### Depends on

- Blocks: Bundle 4. Depends on: nothing.
**Shipped:** commit ba6ab03, deployed to production

---

## Bundle 4 — Extend bulk upload to match Bundle 3 ✅ (shipped)

The tenant/lease bulk upload must accept the same optional deposit columns, so a landlord uploading 50 tenants fills them in one file instead of editing every lease afterwards.

### Current state

The bulk tenant upload template has a single `deposit_amount` column. Required columns are only tenant name and phone; lease columns are optional, and rows without lease details create a tenant only. A preview step already exists and writes nothing. When a lease is created from the upload, one base deposit charge is created if `deposit_amount` is above zero. There are no per-charge-type deposit columns today.

### What to do

1. Add the four optional columns from Bundle 3 (water, garbage, electricity, service charge deposits) to the tenant/lease bulk upload template, in both the CSV and Excel downloads.
2. Keep the upload backward-compatible: a file without the new columns is still accepted and behaves exactly as today. Missing columns are never an error.
3. Keep required-column behaviour unchanged: tenant name and phone stay the only required columns.
4. Parse each new column the same way the base deposit is parsed today: blank means not charged; a valid amount above zero creates that deposit charge on the uploaded lease; an invalid amount rejects that row with a clear, row-specific message.
5. Show the new values in the existing preview step, per row, before anything is committed. Preview still writes nothing.
6. On commit, create each filled optional deposit charge on the uploaded lease, identical to Bundle 3's behaviour.

### How to test

- Upload an old-format template (no new columns): import succeeds exactly as before, with only the base deposit behaviour.
- Upload the new template with optional deposit columns filled: each uploaded lease gets the matching deposit charges.
- Preview before committing: the new deposit values are visible per row, and cancelling the preview creates nothing.
- Upload a row with an invalid optional deposit value (e.g. text or a negative amount): that row is rejected with a clear message naming the column and value; valid rows are unaffected.
- Upload rows where some optional columns are blank: those charges are simply not created, matching Bundle 3's blank behaviour.

### Depends on

- Depends on: Bundle 3 (same fields, same charge generation). Blocks: nothing.
**Shipped:** commit 77ad96b, deployed to production

---

## Preserved from the previous sprint (still valid, not bundles here)

The previous version of this document covered UX/navigation work that is still valid but is not part of Bundles 1–4:

- Responsive tables with contextual search and pagination on Billing, Payment History, and Rent Roll.
- A collapsible Financial group in the sidebar, second after Dashboard, with a fixed top navbar.
- Page titles matching menu names, and a clearly labelled "Upload Here" choose-file button on upload pages.
- Clickable rent-roll rows that open tenant/lease detail.
- A landlord dashboard outstanding-rent widget and a property performance graph tied to the property selector.
- One consistent login page and one consistent signup page from every entry path.

Keep that work visible in planning. It is scheduled around, not inside, this sprint's four bundles.

---

## Backlog — explicitly NOT in this sprint

Kept visible so nothing is lost. Do not start these in this sprint:

- Print / export for reports. Reports currently do not print or export.
- Draft → Review → Approve/Send flow for landlord statements, with the month locked once sent. Bundle 1 (post-hoc correction) is the smaller step that comes first.
- Configurable deposit types in the fully general sense — broader than Bundle 3's four fixed optional fields.
- Vacancy alerts to agents when a unit goes empty. Future item — do not schedule.

---

## Pilot readiness — January landlords

The two landlords joining in January will be onboarded on the flows delivered by Bundles 1–4: correcting entries before statements go out, transferring tenants between units without losing history, charging optional per-type deposits only where they apply, and loading tenants in bulk with those same deposit columns. Their standard is high, so each bundle ships only when its checks pass exactly as written.

### How to test this with a pilot landlord

Hand this short list to the pilot landlord and work through it together in the live system:

- Correct a wrong payment and a wrong charge, then confirm the landlord's activity log shows both edits.
- Transfer a tenant from one unit to another, then confirm balance, deposit, and history on both units.
- Create a lease with only the base deposit, then one with optional water and service-charge deposits, and confirm the right charges appear.
- Upload a small tenant file using the new template, check the preview, and commit it.
- Try to submit a lease with no base deposit and confirm the system stops you with a clear message.
