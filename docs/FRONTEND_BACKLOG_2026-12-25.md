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
