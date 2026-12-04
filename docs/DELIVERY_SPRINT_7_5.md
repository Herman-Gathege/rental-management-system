<!-- docs/DELIVERY_SPRINT_7_5.md -->
# AlphaOne Sprint 7.5 --- Delivery Review & Implementation Plan

> **Cross-reference (added 4 Dec 2026):** This document remains the historical Sprint
> 7.5 review/plan. The current implementation status, the production dashboard root-cause
> fix (missing imports in `DashboardContent.jsx`), and executed test results are recorded
> in `DELIVERY_PROGRESS.md`. This historical record is not rewritten to imply earlier
> completion than actually occurred.

**Repository:** `Herman-Gathege/rental-management-system`\
**Sprint branch:** `sprint-7.5-payment-upload-ux`\
**Reviewed commit:** `c873a2349b43a4cb0d9c33c6ff099ae9169779e4`\
**Integration baseline:** `final-mvp1` (previously observed at
`5e71ea1aefd2ba767e072b0d8d065ab1fb0ad8b1`)\
**Implementation assistant:** Kilo Code VS Code extension --- free
version\
**Document purpose:** A controlled delivery plan that groups related
work, defines acceptance criteria, and keeps implementation small enough
for Kilo's free-tier workflow.

------------------------------------------------------------------------

## 1. Review outcome and current status

### What is established

-   Sprint 7.5 was developed on `sprint-7.5-payment-upload-ux`, at
    commit `c873a2349b43a4cb0d9c33c6ff099ae9169779e4`.
-   The sprint's stated work includes payment-upload UX and the
    requested E/F changes.
-   The user explicitly requires:
    -   **Money** to be the second item in the **owner sidebar**,
        immediately after Dashboard. It must not be moved to the navbar.
    -   Sidebar navigation and main-page content to scroll
        independently, while the overall application layout remains
        fixed.
    -   Standard, dependable session-expiry handling that invalidates
        stale authentication and takes the user back to login with a
        clear message.
    -   Proportionate bot/abuse protection, not unnecessary friction.
    -   Tests for the implemented behavior.
-   The exact release archive was built and deployed to the production
    host. The public website returned HTTP 200, the API health endpoint
    returned HTTP 200 with `{"status":"healthy"}`, and the backend
    container reached healthy status.
-   A deployment defect was discovered: the release archive did not
    contain migration `c9d0e1f2a3b4_org_settings_automation_runs.py`,
    although the production database was stamped at `c9d0e1f2a3b4`. The
    original migration was recovered from Git commit `9ca56be` and added
    to the staged release. Alembic then reported `c9d0e1f2a3b4 (head)`
    for both release head and production current revision.

### What is not yet proven

A successful HTTP health check proves that the service is running; it
does **not** prove that every Sprint 7.5 feature works correctly. The
following still require browser-level verification and/or automated
tests:

-   Money placement and role-specific sidebar behavior.
-   Independent scrolling at desktop and mobile widths.
-   Expired, invalid, missing, and revoked session behavior.
-   Login/logout behavior after session expiry.
-   Payment evidence upload, validation, storage, retrieval, and
    authorization.
-   Regression safety for existing payment and tenant workflows.
-   Whether the missing migration is restored in the **source branch**,
    not merely in the production release directory.

**Review limitation:** This is a delivery review based on the recorded
branch/commit, requirements, deployment evidence, and the migration
incident. The complete source diff and test suite have not been
independently inspected in this review. Do not interpret this document
as a claim that all code-level implementation details have already
passed review.

### Immediate delivery judgment

**Status: deployed and service-healthy; feature acceptance and
source-branch cleanup remain open.**

Do not start another broad redesign. First verify the current behavior,
then address only demonstrated gaps. Preserve the working production
deployment while reconciling the source branch.

------------------------------------------------------------------------

## 2. Delivery principles

1.  Work from the exact Sprint 7.5 branch and compare it with the agreed
    integration baseline before changing code.
2.  Do not overwrite or reset the production checkout or production
    environment.
3.  Do not change database revision stamps manually. Migration files and
    database history must agree.
4.  Keep payment evidence private and protected by existing
    organization/property/role authorization.
5.  Do not introduce new authentication infrastructure, CAPTCHA
    providers, or third-party services unless the existing architecture
    demonstrably requires them.
6.  Follow existing project patterns, naming, design tokens, API
    conventions, and test framework.
7.  Make small, reviewable changes. Avoid broad refactors unrelated to
    acceptance criteria.
8.  Kilo Code is being used as a VS Code extension in its free version,
    not as a CLI agent. Work in short tasks with explicit file scope and
    verification after each group.
9.  Never ask Kilo to implement all groups in one large autonomous task.
10. Do not claim a test passed unless its command was run and its result
    was observed.

------------------------------------------------------------------------

## 3. Group A --- Payment evidence upload and review experience

### Objective

Deliver a reliable, understandable payment-evidence workflow that works
with the existing AlphaOne payment model and current
communication/evidence implementation.

The repository contains a document named
`WHATSAPP_PAYMENT_EVIDENCE_IMPLEMENTATION.md`. Kilo must read this and
the existing payment implementation before changing anything. Treat the
existing document and code as the source of truth; do not invent a
parallel evidence workflow.

### Required review

-   Trace the current payment creation and payment-review flow from
    frontend to backend.
-   Identify existing upload endpoints, accepted file types, size
    limits, storage provider/path, database fields, and authorization
    checks.
-   Establish whether evidence can originate from a user upload,
    WhatsApp workflow, or both, and preserve the existing intended
    behavior.
-   Check whether upload state, success/failure feedback, loading state,
    retry behavior, and uploaded-file display are consistent.
-   Check that payment evidence is associated with the correct
    organization/property/payment and cannot be accessed across tenants
    or organizations.
-   Check how missing, invalid, oversized, unsupported, or failed
    uploads are handled.
-   Confirm that uploaded files are not exposed through guessable public
    URLs or unrestricted static paths.

### Acceptance criteria

-   [ ] An authorized user can upload supported evidence to the correct
    payment.
-   [ ] The interface clearly communicates upload progress, success, and
    failure.
-   [ ] Invalid file types and files exceeding configured limits are
    rejected safely, with useful user feedback.
-   [ ] Failed uploads do not create misleading payment/evidence success
    states.
-   [ ] Existing evidence can be viewed or downloaded only by authorized
    users.
-   [ ] Organization/property/payment scoping is enforced by the
    backend, not only hidden in the UI.
-   [ ] Existing WhatsApp-related evidence behavior remains compatible.
-   [ ] Existing payment review, approval, rejection, and reconciliation
    behavior is not broken.
-   [ ] Tests cover successful upload, invalid file, oversized file,
    failed upload, retrieval, and unauthorized/cross-organization
    access.

### Implementation boundaries

-   Prefer existing upload and storage services over creating new ones.
-   Do not store raw file contents in ordinary database columns unless
    that is already the established design.
-   Do not make private evidence publicly accessible to simplify
    previews.
-   Do not weaken MIME/type validation or authorization to make tests
    pass.
-   Keep upload UI changes limited to the payment/evidence surfaces that
    need them.

------------------------------------------------------------------------

## 4. Group B --- Owner navigation and Money placement

### Objective

Make the Money destination easy to find while preserving the established
owner navigation structure.

### Non-negotiable placement

The owner sidebar order must begin:

1.  Dashboard
2.  Money

Money belongs in the **sidebar**, directly after Dashboard. It must not
be moved into the top navbar.

### Required review

-   Inspect the owner sidebar/navigation component and route
    configuration.
-   Confirm that the Money item uses the existing route and active-state
    behavior.
-   Check role/permission visibility for owner, manager, tenant, and any
    other supported roles.
-   Check desktop and mobile navigation variants so placement does not
    diverge.
-   Check that the change does not duplicate Money in another navigation
    surface.

### Acceptance criteria

-   [ ] For an owner, Dashboard is first and Money is second in the
    sidebar.
-   [ ] Money is not added to the navbar.
-   [ ] The correct active state appears on the Money route and its
    relevant child pages.
-   [ ] Existing role and permission rules remain intact.
-   [ ] Other navigation items retain their intended order and
    destinations.
-   [ ] Navigation works at supported desktop and mobile breakpoints.
-   [ ] Automated tests cover ordering, route navigation, and role
    visibility where the current test setup supports them.

------------------------------------------------------------------------

## 5. Group C --- Fixed application shell and independent scrolling

### Objective

Keep the application shell stable while allowing the sidebar and main
content to scroll independently.

### Intended behavior

-   The overall application shell remains fixed to the available
    viewport height.
-   The sidebar has its own vertical scroll region.
-   The main content has its own vertical scroll region.
-   Scrolling the sidebar must not scroll the main content.
-   Scrolling the main content must not move the sidebar.
-   On smaller screens, preserve the existing responsive navigation
    pattern; do not force a desktop two-column layout onto mobile.

### Required review

-   Identify the application layout/root shell, sidebar wrapper, main
    content wrapper, and any nested scroll containers.
-   Inspect current `height`, `min-height`, `overflow`, `position`, and
    flex/grid rules.
-   Check sticky headers, dialogs, dropdowns, mobile drawer behavior,
    and pages with long tables/forms.
-   Check for nested scroll traps and content clipped behind fixed
    headers/footers.
-   Use existing design tokens and layout conventions.

### Acceptance criteria

-   [ ] At desktop viewport sizes, the application shell fits the
    viewport without an unintended body-level scroll.
-   [ ] Sidebar content can scroll without moving the main content.
-   [ ] Main content can scroll without moving the sidebar.
-   [ ] Sidebar navigation remains visible and usable while main content
    is scrolled.
-   [ ] Long main pages remain fully reachable.
-   [ ] Mobile navigation remains usable and does not trap the user in
    an inaccessible scroll region.
-   [ ] Dialogs, menus, tables, and upload controls are not clipped by
    overflow rules.
-   [ ] Tests or a repeatable manual viewport checklist verify desktop
    and mobile behavior.

------------------------------------------------------------------------

## 6. Group D --- Authentication, session lifecycle, and proportionate abuse protection

### Objective

Make expired or invalid sessions fail closed, clear stale client
authentication, and return the user to login with a clear explanation.

### Expected session behavior

Handle at least:

-   Missing access token.
-   Expired access token.
-   Invalid/malformed token.
-   Revoked or otherwise rejected session, if supported by the current
    backend.
-   A protected API request returning HTTP 401.
-   Logout followed by navigation to a protected route.
-   Multiple concurrent requests failing because the session is no
    longer valid.

### Acceptance criteria

-   [ ] A protected request with an expired/invalid session does not
    leave the user appearing authenticated.
-   [ ] Stale access/refresh credentials are cleared using the existing
    token-storage strategy.
-   [ ] The user is redirected to the login page.
-   [ ] The login page displays a clear session-expired message without
    exposing token details or backend internals.
-   [ ] The redirect does not create an infinite loop.
-   [ ] Public routes and login requests are not incorrectly
    intercepted.
-   [ ] Concurrent 401 responses do not trigger repeated redirects,
    duplicate cleanup, or a flood of notifications.
-   [ ] Logout reliably clears the session and protected pages remain
    inaccessible afterwards.
-   [ ] A valid session continues to work and is not unnecessarily
    logged out.
-   [ ] Backend authorization remains authoritative; frontend route
    guards are not treated as security controls.

### Bot and abuse protection

Use the protections already supported by the application and deployment:

-   Apply or verify server-side rate limits for login and other
    sensitive authentication endpoints.
-   Use generic authentication failure messages where appropriate to
    reduce account enumeration.
-   Validate credentials and request payloads server-side.
-   Preserve secure password hashing and existing account
    lockout/throttling controls.
-   Log security-relevant events without logging passwords, tokens, or
    other secrets.
-   Avoid adding CAPTCHA or an external bot-detection service unless
    there is a demonstrated abuse requirement and the team explicitly
    approves the added dependency.

### Tests

-   [ ] Expired token returns the expected unauthorized response.
-   [ ] Invalid token returns the expected unauthorized response.
-   [ ] Valid token still accesses permitted resources.
-   [ ] Frontend clears stale auth state and redirects once on 401.
-   [ ] Session-expired message appears on login.
-   [ ] Logout clears auth state.
-   [ ] Public/login endpoints are not broken by the interceptor.
-   [ ] Rate-limit behavior is tested if rate limiting is implemented or
    already configured.

------------------------------------------------------------------------

## 7. Group E --- Regression, integration, and release integrity

### Objective

Ensure the Sprint 7.5 work is safe to integrate with `final-mvp1` and
does not regress existing AlphaOne workflows.

### Mandatory migration-history repair

The production deployment exposed a source/release mismatch:

-   Production database revision: `c9d0e1f2a3b4`.
-   The staged release initially lacked
    `c9d0e1f2a3b4_org_settings_automation_runs.py`.
-   The original migration was recovered from Git commit `9ca56be`.
-   After restoring it to the staged release, Alembic reported
    `c9d0e1f2a3b4 (head)` and production current revision also reported
    `c9d0e1f2a3b4`.

This manual production-release correction must not remain an
undocumented one-off.

### Acceptance criteria

-   [ ] The exact original migration file is present in the source
    branch that will be delivered.
-   [ ] The migration's `revision` and `down_revision` identifiers are
    unchanged from the recovered original.
-   [ ] Alembic reports one expected head, or any multiple-head
    structure is explicitly understood and resolved through a proper
    merge migration.
-   [ ] A clean test database can upgrade from its documented starting
    revision to head.
-   [ ] A copy/restored test database representing the production schema
    can run `alembic current` and `alembic upgrade head` safely.
-   [ ] No manual database stamping is used to conceal a missing
    migration.
-   [ ] The migration does not accidentally recreate tables/columns
    already represented by the database revision.
-   [ ] The production `.env`, Caddy configuration, database volume,
    Redis volume, and uploads storage are preserved.
-   [ ] No database dumps, credentials, private uploads, or environment
    files are added to Git.
-   [ ] Integration with `final-mvp1` is reviewed before merging.
-   [ ] The final commit and release archive are traceable to the same
    source revision.

### Regression areas

At minimum, test:

-   Login, logout, and protected-route access.
-   Owner sidebar navigation.
-   Money pages and payment listing.
-   Payment creation and evidence upload/review.
-   Tenant/property scoping.
-   Existing WhatsApp/payment-evidence paths.
-   Organization settings and automation-related behavior.
-   Existing backend and frontend test suites.

------------------------------------------------------------------------

## 8. Kilo Code free-version execution strategy

Use Kilo as a focused coding assistant, not as an unrestricted
autonomous agent. Keep each task small enough to inspect and validate
before continuing.

### Operating rules for every task

1.  Open the repository at the intended local working copy and confirm
    the branch before edits.
2.  Ask Kilo to inspect relevant files and report findings before asking
    it to change code.
3.  Give it one group and a narrow scope at a time.
4.  Tell it not to edit unrelated files, rewrite architecture, or
    install dependencies without explaining why.
5.  Ask it to list the files it intends to change before implementation.
6.  Review the diff after each task.
7.  Run the smallest relevant test first, then the broader suite.
8.  If a task becomes too large, split it into smaller prompts rather
    than increasing autonomy.
9.  Do not paste secrets, production `.env` contents, access tokens,
    database dumps, or private tenant data into Kilo.
10. Do not allow Kilo to deploy to production or run destructive
    database commands.

### Recommended task sequence

**Task 0 --- Read-only reconnaissance**

Ask Kilo to inspect the repository and produce: - Current branch and
commit. - Comparison against `final-mvp1`. - Changed-file list and
grouped change summary. - Existing relevant frontend/backend tests and
available test commands. - Existing architecture for payment evidence,
sidebar/layout, authentication, and Alembic. - Any missing migration
files, tracked backups, secrets, or suspicious generated files. - A
proposed implementation plan without editing files.

Stop and review its report before proceeding.

**Task 1 --- Source and migration integrity**

Resolve the missing `c9d0e1f2a3b4` migration in the source branch using
the exact original file recovered from commit `9ca56be`. Verify the
complete migration graph and ensure no duplicate or conflicting
migration exists. Do not alter database revision stamps.

**Task 2 --- Payment evidence**

Review and complete Group A only. Add/adjust focused tests. Review the
diff and run relevant tests before moving on.

**Task 3 --- Navigation and layout**

Implement Groups B and C. Keep sidebar ordering and scroll behavior in
separate, reviewable changes if that reduces risk. Add focused tests or
document manual checks.

**Task 4 --- Session lifecycle**

Implement Group D. First map the existing token storage, API
client/interceptor, auth context, route guards, and backend auth
controls. Avoid introducing a second competing auth mechanism. Add
focused frontend and backend tests.

**Task 5 --- Integration and regression**

Compare the final branch with `final-mvp1`, resolve conflicts
deliberately, run backend/frontend suites, inspect migration heads, and
review the final changed-file list. Do not merge or deploy until the
owner reviews the diff and results.

------------------------------------------------------------------------

## 9. Suggested Kilo prompts

### Prompt 0 --- Reconnaissance only

> You are reviewing AlphaOne, a production rental-management
> application. This is a read-only reconnaissance task. Do not edit
> files, install dependencies, run migrations, change environment
> variables, or deploy anything.
>
> Inspect the current branch and compare it with `final-mvp1`. Review
> Sprint 7.5 against `DELIVERY_SPRINT_7_5.md`.
>
> Report: 1. Current branch and commit. 2. Changed files grouped by
> payment evidence, navigation, layout/scrolling,
> authentication/session, migrations, tests, and documentation. 3.
> Relevant implementation files and how the current flows work. 4.
> Existing tests and the actual test commands defined by the project. 5.
> Missing/weak tests against the acceptance criteria. 6. Migration graph
> and whether revision `c9d0e1f2a3b4` exists in the source branch. 7.
> Any sensitive files, database backups, environment files, or generated
> artifacts tracked by Git. 8. A small-step implementation plan ordered
> by risk and dependencies.
>
> Distinguish verified facts from assumptions. Cite file paths and
> relevant symbols. Do not claim tests passed unless you ran them. Stop
> after the report.

### Prompt template --- One implementation group at a time

> Implement **Group \[A/B/C/D/E\] only** from `DELIVERY_SPRINT_7_5.md`.
>
> First inspect the existing implementation and tests. Follow existing
> project patterns. Before editing, list the exact files you intend to
> change and explain why each is necessary.
>
> Constraints: - Do not refactor unrelated modules. - Do not introduce
> new dependencies or services unless essential; explain and wait for
> approval first. - Do not change production configuration, secrets,
> database data, or deployment files. - Preserve existing authorization
> and tenant/organization isolation. - Add focused tests for the
> acceptance criteria in this group. - Do not weaken validation or
> security to make tests pass.
>
> Implement only after the scope is clear. Then report changed files,
> behavior changes, tests run and exact results, remaining gaps, and any
> manual verification needed. Stop after this group.

### Prompt --- Review the diff after each group

> Review the current uncommitted diff for the group just completed
> against `DELIVERY_SPRINT_7_5.md`. Do not edit files.
>
> Look for correctness, security, tenant isolation, regressions,
> accessibility, responsive behavior, error handling, migration risks,
> and missing tests. Identify concrete findings with file paths and line
> references. Separate blockers from improvements. Verify that no
> unrelated files changed. Stop with a concise review report.

------------------------------------------------------------------------

## 10. Final delivery checklist

### Functional acceptance

-   [ ] Payment evidence workflow passes Group A.
-   [ ] Money is second in the owner sidebar after Dashboard.
-   [ ] Money is not in the navbar.
-   [ ] Sidebar and main content scroll independently.
-   [ ] Session expiry clears stale authentication and redirects with a
    message.
-   [ ] Proportionate server-side abuse protections are present.
-   [ ] Existing role, tenant, property, and organization boundaries
    remain enforced.

### Engineering acceptance

-   [ ] Original missing migration is committed to the source branch.
-   [ ] Alembic graph is valid and expected head is unambiguous.
-   [ ] Backend tests pass.
-   [ ] Frontend tests pass.
-   [ ] Relevant integration tests pass.
-   [ ] Manual browser checks pass at desktop and mobile sizes.
-   [ ] No unrelated refactors or dependencies were added.
-   [ ] No secrets, database dumps, or private uploads are tracked.
-   [ ] Final diff is reviewed against `final-mvp1`.
-   [ ] Release source revision is traceable and reproducible.

### Production acceptance

-   [ ] Website responds successfully.
-   [ ] API health endpoint responds successfully.
-   [ ] Backend and frontend containers are healthy/running.
-   [ ] Existing data and uploaded evidence remain intact.
-   [ ] Login, Money navigation, scrolling, session expiry, and evidence
    upload have been tested in the live browser.
-   [ ] Rollback approach is documented before any subsequent production
    deployment.

------------------------------------------------------------------------

## 11. Definition of done

Sprint 7.5 is considered delivered only when all required acceptance
criteria are either verified or explicitly recorded as deferred with the
user's approval; automated tests pass; migration history is reproducible
from source; the integration diff is reviewed; and live browser
verification confirms the expected user experience.

A healthy homepage or API endpoint alone is not sufficient evidence of
feature completion.
