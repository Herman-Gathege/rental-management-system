# AlphaOne — Deployment Agent

**Purpose:** Define a restricted, repeatable deployment workflow that works with the existing `AGENT.md` and `DEPLOYMENT_RULES.md`.  
**Status:** Policy document only — no deployment is performed by creating this file.  
**Server:** SSH `webloom@165.245.251.183` — production application checkout `/opt/webloom/rental-management-system`.  
**Public URLs:** `https://alphaone.africa` (frontend), `https://api.alphaone.africa` (API).

---

## 1. Relationship to existing documents

Read `AGENT.md` and `DEPLOYMENT_RULES.md` in full before any deployment-related task. This document supplements — and does not replace — them. All existing project development rules in `AGENT.md` remain in force:

- Section 23 — NO GIT OPERATIONS: no autonomous checkout/switch, reset, clean, stash, merge/rebase, cherry-pick, commit, push/pull, branch deletion, history rewriting. Read-only Git inspection allowed. The human developer controls Git.
- Section 24 — NO SUDO.
- Section 25 — NO INFRASTRUCTURE CHANGES unless explicitly instructed (`docker-compose.yml`, `Dockerfile`, `Caddyfile`, `nginx.conf`, `.env`, `.*`).
- Section 40 — Deployment engineering performed ONLY when explicitly requested by the user.

From `DEPLOYMENT_RULES.md`:

- Section A — actual infrastructure (server, paths, compose project, services, Caddy, public URLs).
- Section B — Git safety (AI agents must not autonomously execute Git mutations; user performs Git mutations manually).
- Section C — deployment authorization (local changes do not authorize production deployment; explicit approval for production mutations).
- Section D — database and Alembic safety (backup before migrations, verify migration chain, never restore/delete production data without explicit approval).
- Section E — release management (versioned release directories, preserve Compose config and `.env`, validate compose config, build only approved services, restart only services needing update, do not restart Caddy).
- Section F — environment configuration (never overwrite production `.env`, never expose credentials).
- Section G — verification and rollback (container status, logs, Alembic current/heads, frontend HTTP status, API health `/health`, auth workflows; preserve previous release for rollback; database rollback separate, requires explicit authorization).
- Section H — environment setup (Python/Node versions, lockfiles, deterministic installs).
- Section I — required deployment report.
- Section J — scope & non-AlphaOne isolation (confined to `rental-management-system`, `/opt/webloom/releases`, `/opt/webloom/backups`; no other apps/databases/services on the host).

A Markdown policy is not a technical sandbox. Enforcement requires restricted server permissions or deployment-script controls (e.g., a dedicated deployment user/script limited to the release directories, backup directory, and the `rental-management-system` Compose project, with no sudo, no Docker socket write outside the project, no `.env`/Compose modification). Document those controls before the first deployment.

---

## 2. Deployment agent operating mode

The user says: **"Use deploy/deployment to deploy commit [commit hash] to AlphaOne production."**

The deployment agent must then execute the following sequence, in order:

### Step 1 — Read `AGENT.md`
Confirm the project rules, safety boundaries, and deployment-engineering section are understood.

### Step 2 — Read `DEPLOYMENT_RULES.md`
Confirm the infrastructure, authorization, safety, and reporting rules are understood.

### Step 3 — Read this `DEPLOYMENT_AGENT.md`
Confirm the workflow and authorization boundaries are understood.

### Step 4 — Confirm the exact requested branch and commit
- Confirm the branch is `deploy/deployment`.
- Confirm the exact commit hash requested.
- Read-only Git inspection only: `git rev-parse <commit>`, `git log -1 <commit>`, `git show --stat <commit>`.
- Never deploy an unknown, dirty, or unapproved commit. Verify commit identity before proceeding.
- The user performs the Git merge into `deploy/deployment` manually. The agent does not merge.

### Step 5 — Inspect the production server state
Read-only checks only:
- `docker compose -f /opt/webloom/rental-management-system/docker-compose.yml ps` (container status).
- Confirm container names, compose project (`rental-management-system`), paths, and running Compose configuration on the host.
- Confirm the shared reverse proxy `rental_caddy` is running (read-only status check; do not restart).
- Do not access any other application, directory, database, or Compose project on the host (Section J).

### Step 6 — Confirm the production checkout and Compose configuration are safe
- Confirm the production Compose configuration and `.env` remain in `/opt/webloom/rental-management-system`.
- Confirm they will NOT be overwritten as part of this deployment.
- Validate Compose configuration (`docker compose config`) — read-only validation.
- Confirm persistent volumes, uploads, database, Redis, and shared Caddy are preserved.

### Step 7 — Create and verify a fresh database backup
- Backup location: `/opt/webloom/backups`.
- Create a fresh production database backup before any migration or release change.
- Verify backup integrity (e.g., confirm the backup file exists and is non-empty; do not restore without explicit authorization).
- Record backup location and integrity in the deployment report.

### Step 8 — Verify the complete Alembic migration chain in the proposed release
- Inspect `alembic heads`, `alembic current`, and migration history in the release source.
- Ensure the complete migration chain is included in the release.
- Never fabricate missing migrations or edit the `alembic_version` table manually.
- Note: the backend entrypoint (`backend/docker-entrypoint.sh`) automatically runs `alembic upgrade head` on container startup. Inspect whether the entrypoint runs migrations before manually running them; do not run migrations twice unless the entrypoint is known not to run them.

### Step 9 — Prepare the versioned release
- Construct the release in a versioned directory under `/opt/webloom/releases`.
- Build from the exact approved Git commit (`deploy/deployment` at the requested commit hash).
- Verify commit identity and release checksum.
- Exclude `.env`, secrets, backups, uploads, virtual environments, caches, and `node_modules`.
- Preserve the production Compose configuration.
- Preserve existing persistent volumes and upload storage.

### Step 10 — Validate the Compose configuration
- `docker compose config` against the release (read-only validation).
- Confirm only the required application services are involved.

### Step 11 — Build only the required application services
- Build only the services that need updating (backend, frontend as applicable).
- Backend: `python:3.11-slim-bookworm`, `backend/requirements.txt`, `backend/venv`.
- Frontend: `node:20-alpine`, `frontend/package.json`, `frontend/package-lock.json`. Pin Node version from the frontend `Dockerfile` (`node:20-alpine`) unless a version file exists.
- Deterministic dependency installation; do not upgrade packages or regenerate lockfiles without authorization.

### Step 12 — Apply migrations only when necessary and explicitly authorized
- Migrations run via the backend entrypoint on container startup, or manually only when explicitly authorized and the entrypoint is known not to run them.
- Never run migrations twice.
- Database restoration is a separate operation requiring explicit approval.

### Step 13 — Restart only the approved application services
- Restart only the services that need updating (e.g., backend and/or frontend).
- Never routinely run `docker compose down`, `docker system prune`, or recreate unrelated services.
- Do not restart the shared Caddy proxy (`rental_caddy`) for an application-only update.

### Step 14 — Verify container health, frontend, API, logs, and essential application behavior
- Container status (`docker compose ps`).
- Backend and frontend logs.
- Alembic migration state (`alembic current`, `alembic heads`).
- Frontend HTTP status.
- API health endpoint (`/health`) → expect `{"status":"healthy"}`.
- Authentication and essential application workflows (login, protected-route access).
- Public URL results: `https://alphaone.africa`, `https://api.alphaone.africa`.

### Step 15 — Report the deployment
Report:
- Source branch (`deploy/deployment`).
- Exact commit.
- Release directory.
- Backup location and integrity.
- Alembic current/head.
- Services built and restarted.
- Health-check results.
- Public URL results.
- Rollback target.
- Outstanding risks.

---

## 3. Authorization boundaries

- Deployment instructions do not grant unrestricted server administration.
- Never modify DNS, firewall, SSH configuration, system packages, Docker installation, Caddy routing, production credentials, or unrelated infrastructure.
- Never delete database data or restore backups without separate explicit authorization.
- Never run destructive cleanup commands (`docker system prune`, `docker volume rm`, `rm -rf` on data, etc.).
- Never expose secrets (no `.env` contents, credentials, tokens in logs or AI responses).
- Never perform autonomous Git mutations.
- Do not run application development or unrelated maintenance tasks while in deployment mode.
- Stop and request user approval whenever a required action falls outside the documented deployment scope.

---

## 4. Rollback

Document an application-release rollback procedure that preserves the database and user uploads:

- Preserve the previous working release directory under `/opt/webloom/releases`.
- To roll back an application release: point the running Compose services at the previous release's image/build (or recompose using the previous release directory), restart only the affected application services, and verify health.
- Do not touch the database, uploads, or persistent volumes during an application rollback.
- Database restoration is a separate operation requiring explicit explicit authorization and is NOT part of application rollback.

---

## 5. Required deployment report

For every deployment task, report:

1. Target environment (production).
2. Approved branch (`deploy/deployment`) and exact commit.
3. Files changed (release contents).
4. Migrations included (Alembic chain verification).
5. Backup status (location and integrity).
6. Commands executed, categorized as read-only, local mutation, or production mutation.
7. Services affected (built and restarted).
8. Tests and health checks.
9. Rollback plan (previous release directory; database restoration separate).
10. Remaining risks and approvals needed.

Do not perform a deployment as part of creating this document.
