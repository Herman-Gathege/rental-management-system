# AlphaOne Deployment Engineering Rules

Deployment preparation and deployment engineering are performed ONLY when explicitly requested by the user. Read this file in full before any deployment-related task.

These rules govern local development, staging, and production operations for the AlphaOne Rental Management System. They supplement, and do not replace, the project development rules in AGENT.md.

## A. Actual AlphaOne infrastructure

Production server:

- SSH: `webloom@165.245.251.183`
- Application checkout: `/opt/webloom/rental-management-system`
- Release directories: `/opt/webloom/releases`
- Database backups: `/opt/webloom/backups`
- Compose project: `rental-management-system`
- Services: backend, frontend, postgres, redis
- Shared reverse proxy: `rental_caddy` (Caddy)

Public URLs:

- `https://alphaone.africa`
- `https://api.alphaone.africa`

The live Compose configuration and production `.env` remain in the application checkout. Versioned application releases are staged separately under `/opt/webloom/releases`.

Never assume infrastructure details are unchanged without inspecting the server. Confirm container names, compose project, paths, and the running Compose configuration on the host before deploying.

## B. Git safety

AI agents must not autonomously execute Git mutations, including:

- checkout/switch
- reset
- clean
- stash
- merge/rebase
- cherry-pick
- commit
- push/pull
- branch deletion
- history rewriting

Read-only Git inspection is allowed (for example: `git log`, `git show`, `git diff --stat`, `git rev-parse HEAD`).

The user performs Git mutations manually.

Never deploy an unknown, dirty, or unapproved commit. Verify commit identity and release checksum before deployment.

## C. Deployment authorization

- Local code changes do not authorize production deployment.
- Deployment preparation does not authorize production deployment.
- Require explicit approval for production mutations.
- Never assume permission to modify production environment variables.
- Never make unrelated infrastructure changes.

Distinguish environments:

- Local development: laptop, Vite dev server, local database. Never connect local tests to production databases and never use production credentials locally.
- Staging: a pre-production environment mirroring production; used to validate releases before production.
- Production: `https://alphaone.africa` / `https://api.alphaone.africa` on `webloom@165.245.251.183`. Any production change requires explicit user authorization.

## D. Database and Alembic safety

- Never point production to localhost.
- Never use production credentials in local development.
- Generate migrations against a local development database.
- Review every generated migration before including it in a release.
- Inspect `alembic heads`, `alembic current`, and migration history.
- Ensure the complete migration chain is included in the release.
- Never fabricate missing migrations or edit the `alembic_version` table manually.
- Take and verify a fresh production backup before migrations.
- Never restore or delete production data without explicit approval.

The backend entrypoint (`backend/docker-entrypoint.sh`) automatically runs `alembic upgrade head` on container startup. Inspect whether the entrypoint automatically runs migrations before manually running them; do not run migrations twice unless the entrypoint is known not to run them.

## E. Release management

Use versioned release directories under `/opt/webloom/releases`.

- Build from the exact approved Git commit.
- Verify commit identity and release checksum.
- Exclude `.env`, secrets, backups, uploads, virtual environments, caches, and `node_modules`.
- Preserve the production Compose configuration.
- Preserve existing persistent volumes and upload storage.
- Validate Compose configuration before deployment (`docker compose config`).
- Build only the approved services.
- Restart only the services that need updating.
- Never routinely run `docker compose down`, `docker system prune`, or recreate unrelated services.
- Do not restart the shared Caddy proxy (`rental_caddy`) for an application-only update.

## F. Environment configuration

- Never overwrite production `.env`.
- Never expose credentials in logs or AI responses.
- Use `.env.example` / `env.example` for local setup.
- Keep local and production database configurations separate.
- Do not invent missing environment variables or credentials.

## G. Verification and rollback

After deployment, inspect:

- Container status (`docker compose ps`).
- Backend and frontend logs.
- Alembic migration state (`alembic current`, `alembic heads`).
- Frontend HTTP status.
- API health endpoint (`/health`).
- Authentication and essential application workflows.

Preserve the previous working release for rollback.

A database rollback must be treated separately from an application rollback and requires explicit authorization.

## H. Environment setup

Before installing dependencies:

- Inspect Python and Node versions.
- Respect `.nvmrc`, `.node-version`, `pyproject.toml`, requirements files, and lockfiles.
- Reuse existing virtual environments where appropriate.
- Use deterministic dependency installation.
- Do not upgrade packages or regenerate lockfiles without authorization.
- Never connect local tests to production databases.
- Report missing prerequisites rather than making risky assumptions.

Observed in this repository:

- Backend: `python:3.11-slim-bookworm`, `backend/requirements.txt`, `backend/venv`.
- Frontend: `node:20-alpine`, `frontend/package.json`, `frontend/package-lock.json`.
- No `.nvmrc` or `.node-version` present; pin the Node version from the frontend `Dockerfile` (`node:20-alpine`) unless a version file exists.

## I. Required deployment report

For every deployment task, report:

1. Target environment (local / staging / production).
2. Approved branch and commit.
3. Files changed.
4. Migrations included.
5. Backup status.
6. Commands executed, categorized as read-only, local mutation, or production mutation.
7. Services affected.
8. Tests and health checks.
9. Rollback plan.
10. Remaining risks and approvals needed.

Stop after documentation review. Do not deploy anything unless explicitly requested and authorized.

## J. Scope & non-AlphaOne isolation

AI agents are strictly confined to the **AlphaOne Rental Management System** (`rental-management-system`).

- Never access, inspect, modify, restart, or tamper with any other application, directory, database, or Compose project on the host (`165.245.251.183`) or local machine.
- Operate exclusively within `/opt/webloom/rental-management-system`, `/opt/webloom/releases`, and `/opt/webloom/backups`.
- Never interact with containers outside the `rental-management-system` Compose project (`backend`, `frontend`, `postgres`, `redis`), except for read-only status checks of the shared reverse proxy (`rental_caddy`) when explicitly troubleshooting routing.
- Treat all other applications, domains, and services hosted on the same server or environment as strictly off-limits.
