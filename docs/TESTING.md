# AlphaOne — Agent Testing Guide

**Purpose:** One standard way for agents to run, write and report tests on AlphaOne.
**Read with:** `AGENT.md`, `docs/DEPLOYMENT_RULES.md`, `docs/DEPLOYMENT_AGENT.md`. Where those documents set a safety rule (Git, production, credentials), that rule wins.
**Last reviewed:** 30 Dec 2026, against `mvp-v2`.

This document has two parts:

1. **Review:** what the existing documents say about testing, how tests actually run today, and the gaps.
2. **Guide:** the rules and commands agents follow.

---

## Part 1 — Review of the current workflow

### 1.1 What the existing documents say about testing

| Document | What it says about tests |
|---|---|
| `AGENT.md` | Nothing. It has no testing section, no test command and no test database setup. |
| `DEPLOYMENT_RULES.md` | **C and H:** never connect local tests to production databases. **D:** generate migrations against a local development database. **I.8:** the deployment report must include "Tests and health checks". |
| `DEPLOYMENT_AGENT.md` | **Step 14:** post-deployment health checks (`/health`, login, containers, logs). **Report section 8:** "Tests and health checks". It has no step that runs the test suite before a deployment. |

The documents require test results in the deployment report, but none of them says how to produce those results.

### 1.2 How tests actually run today (observed)

**Backend**
- The tests are in `backend/tests/` (mostly `backend/tests/api/`) and run with **pytest**.
- They run **inside the backend container**, from the repo root in PowerShell:
  `docker compose exec backend python -m pytest -q`
- `backend/tests/conftest.py` sets up the test environment:
  - It sets default values for `PII_ENCRYPTION_KEY`, `PII_BLIND_INDEX_KEY`, `DATABASE_URL`, `SECRET_KEY`, `ALGORITHM` and `ACCESS_TOKEN_EXPIRE_MINUTES`, then imports the app.
  - Tests use an **in-memory SQLite** database. It is created once per run with `Base.metadata.create_all`, **not** with Alembic.
  - Each test runs inside a transaction that is rolled back at the end, so tests don't see each other's data.
  - The shared fixtures are `db`, `landlord_user`, `org`, `landlord_role`, `tenant_role`, `finance_role`, `landlord_membership`, `tenant_user`, `tenant_record`, `active_lease`, `property` and `unit`.
- Tests call **route functions directly** (for example `create_lease(payload=..., current_user=..., db=db)`) instead of going over HTTP. This skips JWT auth.
- **pytest is not part of the backend image.** It had to be installed in the running container (`pip install pytest`), so it is lost whenever the container is rebuilt.
- Known noise in the output that is **not** a failure:
  - an `SAWarning` about table drop order (`messages` and `tickets`) at the end of the run
  - Pydantic `class Config` deprecation warnings
  - an `anyio` pytest-plugin `CallSpec2` warning

**Frontend**
- No automated frontend tests were seen. The check used today is the production build, run from the repo root:
  `cd frontend; npm run build; cd ..`
- Developers also compile-check single files before handing them over.

**Baseline failures (as of 30 Dec 2026)**
- **9 dashboard "Collected" tests fail** on `mvp-v2` (in `tests/api/test_dashboard_collected_rent.py`, for example `test_monthly_history_collects_rent_only`).
- They are out of date: `_monthly_rent_history` now counts all receipts as collected, and the tests still expect rent only. Herman has been told; they are not yet fixed.
- Treat them as known, not as failures caused by your change.

**Who runs what**
- Anne and Herman run the tests and the build on their machines. Agents give the commands and read the results.
- Commits are made by the developer, not the agent (`DEPLOYMENT_RULES.md` B).

### 1.3 Gaps and inconsistencies found

1. **No test gate before deployment.** Nothing requires a green suite before code is merged into `deploy/deployment`.
2. **Migrations are never tested.** Tests build tables with `create_all` on SQLite, so a broken Alembic migration still passes every test. Postgres-only behaviour is not covered either.
3. **pytest is missing from `backend/requirements.txt`** (or a dev requirements file), so a fresh container can't run tests until someone installs it.
4. **Test role names don't match the app.** `conftest.py` creates roles named `landlord`, `tenant` and `finance` (lowercase), while the app compares against `LANDLORD`, `TENANT` and `FINANCE`. Tests that check roles must fix the name themselves (see 2.5).
5. **The test container has real configuration.** The backend container loads the developer's `.env` (Resend key, WhatsApp token). `conftest.py` only sets values that are missing, so the real ones stay. Tests are safe today only because they call route functions directly, and background tasks (emails, WhatsApp) are never run.
6. **`DEPLOYMENT_AGENT.md` refers to `AGENT.md` sections that don't exist.** It cites sections 23, 24, 25 and 40 (no Git, no sudo, no infrastructure changes, deployment only on request). The current `AGENT.md` has 8 sections. Those rules are only written down in `DEPLOYMENT_RULES.md` and `DEPLOYMENT_AGENT.md`.
7. **`AGENT.md` is out of date** (it describes commit `c873a23`):
   - Email goes through **Resend** (`RESEND_API_KEY`), not SendGrid, and email is the default messaging channel; WhatsApp is no longer the only one.
   - Migrations are in `backend/alembic/versions/`, not `app/db/migrations`.
   - The working branch is `mvp-v2`, not `main`.
   - Uploads are saved on local disk (`UPLOAD_DIR`), with links built from `PUBLIC_API_URL`, not S3. `PUBLIC_API_URL` is not in the variable list.
   - The file is called `AGENT.md`, but people refer to it as `AGENTS.md`.
8. **Not confirmed yet:**
   - whether a CI workflow exists (`.github/workflows`)
   - what is in the `"scripts"` section of `frontend/package.json`
   - whether the test PII keys in `conftest.py` are different from the production keys

---

## Part 2 — The testing guide

### 2.1 Ground rules

1. **Local only.** Run tests on a developer machine against local containers. Never run tests on the production server (`165.245.251.183`), inside production containers, or with production credentials or databases.
2. **No Git changes.** Agents may read Git (`git status`, `git diff --stat`, `git log`) but never commit, push, check out, stash, reset or merge. The developer does those (`DEPLOYMENT_RULES.md` B).
3. **No surprise installs.** Don't upgrade packages or regenerate lockfiles. If pytest is missing from the container, say so and give the install command (2.3, step 2). Don't silently work around it.
4. **No real messages.** A test must never send a real email or WhatsApp message (see 2.5).
5. **Report honestly.** Say what was run, what passed, what failed, what is a known baseline failure, and what was **not** tested.

### 2.2 Where commands run

- **Shell:** PowerShell on Windows, from the repo root (`rental-management-system`).
- **Containers:** Docker Desktop with the local stack running (`docker compose up -d`).
- Never use `docker compose down -v` to "fix" tests. It deletes the local database.
- **Searching code in PowerShell:** `Select-String -Recurse` doesn't work. Use:
  `Get-ChildItem -Recurse backend/app -Filter *.py | Select-String -Pattern '...'`

### 2.3 The standard test run (the test gate)

Run these in order before any change is handed over as done, and before anything is merged into `deploy/deployment`.

**Step 1 — Containers are up**
```
docker compose ps
```
The `backend` and `postgres` containers must be running.

**Step 2 — pytest is available**
```
docker compose exec backend python -m pytest --version
```
If this fails with "No module named pytest", run:
```
docker compose exec backend pip install pytest
```

**Step 3 — Migrations are clean** (needed whenever the change adds a migration; good practice every time)
```
docker compose exec backend alembic heads
docker compose exec backend alembic upgrade head
docker compose exec backend alembic current
```
- `alembic heads` must show **exactly one** head. Two heads means two migrations point at the same parent, and that must be fixed before merging.
- `alembic current` must show that same head.
- This is the **only** check of migrations: the tests don't run them (1.3, item 2).

**Step 4 — Full backend suite**
```
docker compose exec backend python -m pytest -q
```

**Step 5 — Frontend build** (needed whenever any file under `frontend/` changed)
```
cd frontend
npm run build
cd ..
```
The build must finish without errors.

**Step 6 — Compare with the baseline** (2.4)

#### Useful variations while working

| Goal | Command |
|---|---|
| One test file | `docker compose exec backend python -m pytest -q tests/api/test_blocked_units.py` |
| Tests whose name matches | `docker compose exec backend python -m pytest -q -k "blocked"` |
| Stop at the first failure | `docker compose exec backend python -m pytest -q -x` |
| Show the full error for one test | `docker compose exec backend python -m pytest -q tests/api/test_x.py::test_name -vv` |
| Hide warnings | add `-p no:warnings` |

Paths given to pytest are relative to `backend/` (the container's `/app`). So write `tests/api/...`, not `backend/tests/api/...`.

### 2.4 Reading the results

1. **Know the baseline before you change anything.** If you can, run the full suite on the unchanged code first and note what fails. Today that is the 9 dashboard "Collected" tests (1.2).
2. **After the change:**

| Result | Meaning | Action |
|---|---|---|
| A test failed before and still fails, with the same error | Baseline | Mention it; no action |
| A test that passed before now fails | **Your change broke it** | Fix it before handing over |
| A test you added fails | Your code or your test is wrong | Fix it |
| A baseline test now passes | It may have been fixed on purpose, or by accident | Mention it so the developer can check |

3. Ignore the known warnings listed in 1.2. Any **new** warning that comes from a file you changed should be reported.
4. Never delete, skip or weaken an existing test to get a green run without the developer's agreement.

### 2.5 Writing backend tests

**Where and how**
- **File:** `backend/tests/api/test_<feature>.py`. Start it with a module docstring saying what is being protected and why.
- **Fixtures:** use the shared ones from `conftest.py` (1.2). Create anything extra inside the test with `db.add(...)` and `db.flush()`. Never use `db.commit()` in test setup.
- **Calling routes:** call the route function directly and pass every dependency yourself:
  ```python
  out = update_unit(unit_id=u.id, payload=UnitUpdate(status="blocked"),
                    current_user=landlord_user, db=db)
  ```
  - Routes that take `background_tasks`: pass `BackgroundTasks()`. The tasks are queued but never run, so no messages go out.
  - Routes that take `request` for audit IPs: pass `None`. The route must handle `None` (for example `get_client_ip(request) if request is not None else None`).

**Rules that prevent false failures**
- **Plain `None` defaults for new optional route parameters.** Write `start_date: Optional[date] = None`, not `= Query(None)`. When a route is called directly, a `Query(None)` default arrives as a truthy `Query` object instead of `None`.
- **Fix role names when the code checks roles.** The fixtures make lowercase roles. When the route compares against `LANDLORD` (or similar), set the name first:
  ```python
  landlord_membership.role.name = "LANDLORD"
  ```
- **At most one refused call per test, and make it the last step.** A route that raises `HTTPException` may roll back the session, which wipes the test's own setup. Put each refusal in its own test, or at the end:
  ```python
  with pytest.raises(HTTPException) as exc:
      create_lease(payload=payload, background_tasks=BackgroundTasks(),
                   current_user=landlord_user, db=db)
  assert exc.value.status_code == 400
  ```

**No real messages**
- Code that sends email or WhatsApp should accept a sender that tests can replace. For example, `deliver_alert_emails(db, items, send=fake_send)` records the calls instead of sending.
- Otherwise use pytest's `monkeypatch` to replace the send function.
- Never call `send_email`, `send_notification` or a provider for real in a test.

**What to cover for each change**
- The new behaviour working (the main case).
- The refusal or validation path (in its own test, per the rule above).
- One check that existing behaviour is unchanged, where the change could affect it.

**What tests can't cover**
- Migrations: use 2.3, step 3.
- Postgres-only SQL.
- Real email or WhatsApp delivery.
- Frontend behaviour: use the build, plus a manual check described in the report.

### 2.6 Frontend checks

- **Required:** `npm run build` passes (2.3, step 5).
- **When you can't run the build:** compile-check each changed file, and say plainly that the full build has not been run.
- **Manual check:** describe the screens and steps the developer should click through to confirm the change. For example: "Edit Unit → set Blocked with a reason → Create Lease shows the unit greyed out".

### 2.7 Test report (required after every change)

End every hand-over with this report. It also feeds item 8 of the deployment report (`DEPLOYMENT_RULES.md` I).

```
## Test report
Branch / commit: <branch> @ <short hash, if known>
Environment: local (Docker Desktop)

Commands run:
- [read-only]       docker compose ps
- [local mutation]  docker compose exec backend alembic upgrade head
- [read-only]       docker compose exec backend python -m pytest -q
- [read-only]       npm run build

Migrations: heads = <id> (single head: yes/no), current = <id>
Backend tests: <passed> passed, <failed> failed, <skipped> skipped
  - Baseline failures (unchanged): <list or "9 dashboard Collected tests">
  - New failures: <list or "none">
  - Tests added: <file — what they cover>
Frontend build: passed / failed / not run (why)
Not tested: <migrations on Postgres, real email delivery, transfer refusal, …>
Manual checks for the developer: <screens and steps>
```

If the tests haven't been run yet, say so: **"Not run yet. Commands to run: …"** Never report results that weren't actually produced.

### 2.8 Don'ts

- Don't run tests against production, or with production credentials.
- Don't run `docker compose down -v`, `docker system prune`, or reset the local database to get tests passing.
- Don't make Git changes (commit, push, checkout, stash, reset).
- Don't skip, delete or loosen existing tests without agreement.
- Don't send real emails or WhatsApp messages from tests.
- Don't call a run "passing" when baseline failures were left out of the report.

### 2.9 Suggested follow-ups (need developer approval)

1. Add `pytest` to a `backend/requirements-dev.txt` (or to `requirements.txt`), so tests run after a rebuild.
2. Fix or update the 9 dashboard "Collected" tests, so the baseline is green.
3. Add a testing section, or a link to this file, in `AGENT.md`, and bring `AGENT.md`'s out-of-date parts up to date (1.3, item 7).
4. Fix the section numbers `DEPLOYMENT_AGENT.md` cites from `AGENT.md` (1.3, item 6).
5. Add "test gate passed (2.3)" as a step in `DEPLOYMENT_AGENT.md` before Step 9 (prepare the release).
6. Confirm the open items in 1.3, item 8.
