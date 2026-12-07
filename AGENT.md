# AlphaOne — Agent Instructions

This document describes the AlphaOne Rental Property Management System as it exists in the repository today. It is a reference for any agent working on this codebase. Do not add roadmaps, speculative features, or invented context. Document only what is verifiable in the code.

---

## 1. Stack and Architecture

- **Backend**: FastAPI (Python 3.11+), SQLAlchemy 2.0, Alembic for migrations
- **Frontend**: React 19 + Vite, served via Nginx in production
- **Database**: PostgreSQL 15
- **Cache/Queue**: Redis 7 (used for token storage and background tasks)
- **Reverse Proxy**: Caddy (handles TLS termination, routes to frontend/backend)
- **Orchestration**: Docker Compose (single `docker-compose.yml` at repo root)
- **Migration Tool**: Alembic (runs automatically on container startup)

---

## 2. Repository Layout

```
Rental-Property-Management-Tool/
├── backend/                 # FastAPI application
│   ├── app/
│   │   ├── api/routes/      # API endpoints (auth, orgs, properties, tenants, leases, payments, etc.)
│   │   ├── core/            # config.py, rate_limit.py, security.py
│   │   ├── db/              # session, models, migrations (alembic/), seed scripts
│   │   ├── models/          # SQLAlchemy models
│   │   ├── schemas/         # Pydantic request/response schemas
│   │   ├── services/        # Business logic (messaging/, payments/, etc.)
│   │   └── main.py          # FastAPI app factory
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/                # React + Vite application
│   ├── src/
│   │   ├── api/             # API clients
│   │   ├── context/         # Auth state (React Context)
│   │   ├── features/        # Feature modules (auth, dashboard, superadmin, etc.)
│   │   ├── routes/          # Routing + guards
│   │   ├── components/      # Shared UI components
│   │   └── styles/          # Global CSS
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── scripts/                 # Operational scripts (pg-backup.sh, etc.)
├── docker-compose.yml       # Single compose file for all services
├── Caddyfile                # Caddy reverse proxy config
├── README.md
└── AGENT.md                 # This file
```

---

## 3. Local Setup and Run Commands

### Prerequisites
- Docker and Docker Compose installed
- No local Python, Node, or PostgreSQL required (everything runs in containers)

### One-Command Start
```bash
docker compose up --build
```

### What Happens on Startup
1. PostgreSQL container boots
2. Backend waits for DB readiness (healthcheck)
3. Alembic migrations run automatically (`alembic upgrade head`)
4. Roles are seeded automatically (`seed_roles`, `seed_checklist_for_all_orgs`, `seed_expense_categories_for_all_orgs`)
5. FastAPI starts on port 8000 (internal)
6. React app is built and served via Nginx on port 80 (internal)
6. Caddy terminates TLS on ports 80/443 and routes to frontend/backend

### Access Points (Local)
| Service | URL |
|---------|-----|
| Frontend | http://localhost |
| Backend API | http://localhost:8000 |
| Swagger Docs | http://localhost:8000/docs |
| pgAdmin (dev profile) | http://localhost:5050 |

### Environment File
- **No root `.env` is committed or required to exist.** The repo ships only `backend/.env.example`.
- `docker-compose.yml` references `.env` via `env_file: - .env` for all services. If the file is absent, Docker Compose will warn but containers will start with empty values for those variables.
- For local development, copy `backend/.env.example` to `.env` at the repo root and fill in values.
- The backend reads configuration through `app.core.config.settings`, which loads from the environment (via `python-dotenv`).

### Stop / Reset
```bash
docker compose down              # stop
docker compose down -v           # stop and remove volumes (full DB reset)
docker compose up --build        # rebuild and restart
```

---

## 4. Environment Variables (Read by the App)

All configuration flows through `app.core.config.Settings` (singleton `settings`). The backend reads the following variables (from `.env` or environment):

### Core
- `DATABASE_URL` — PostgreSQL connection string (required)
- `SECRET_KEY` — JWT signing key (required)
- `ALGORITHM` — JWT algorithm, e.g. `HS256` (required)
- `ACCESS_TOKEN_EXPIRE_MINUTES` — Access token TTL (required, integer)

### Email (SendGrid)
- `SENDGRID_API_KEY`
- `EMAIL_FROM`

### AWS / S3 (document storage)
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `AWS_BUCKET_NAME`
- `AWS_REGION`

### WhatsApp (Meta Cloud API)
| Variable | Required? | Notes |
|---|---|---|
| `WHATSAPP_ENV` | No | `"sandbox"` or `"production"`. **Defaults to `"sandbox"`** if unset. Not listed in `.env.example`. |
| `WHATSAPP_PHONE_NUMBER_ID` | Yes (per env) | Meta phone number ID |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | Production only | Required when `WHATSAPP_ENV=production` |
| `WHATSAPP_ACCESS_TOKEN` | Yes (per env) | Meta access token |
| `WHATSAPP_APP_SECRET` | Yes (per env) | Used for webhook signature verification |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | Yes | Configured in Meta App dashboard for webhook handshake |
| `WHATSAPP_USE_TEMPLATES` | No | `"true"`/`"false"` (default `"false"`) |
| `WHATSAPP_DEFAULT_COUNTRY_CODE` | No | Dial code for phone normalization (default `"254"`) |
| `WHATSAPP_DEFAULT_ORG_ID` | Sandbox only | **SANDBOX FALLBACK ONLY** — used when no `WhatsAppIntegration` row exists for the sandbox phone number. Must NOT be used for tenant ownership or production routing. |

### PII Encryption
- `PII_ENCRYPTION_KEY`
- `PII_BLIND_INDEX_KEY`

### Caddy / Reverse Proxy
- `CADDY_EMAIL` — Email for Let's Encrypt ACME registration

### Redis
- `REDIS_PASSWORD` — Required by `docker-compose.yml` for Redis auth

### Frontend Build Arg
- `VITE_API_URL` — Passed to frontend Docker build (e.g. `https://api.alphaone.africa`)

---

## 5. Messaging: WhatsApp Integration

### Provider
- **WhatsApp (Meta Cloud API)** is the only implemented messaging provider.
- Implemented behind a `BaseMessagingProvider` abstraction (`backend/app/services/messaging/base_provider.py`).
- Concrete implementation: `WhatsAppProvider` (`backend/app/services/messaging/whatsapp_provider.py`).
- The abstraction allows adding other channels (SMS, email) by implementing the same interface and registering in `messaging_service.py`.

### Webhook Endpoint
- **Path**: `POST /webhooks/whatsapp` (and `GET /webhooks/whatsapp` for verification handshake)
- Defined in `backend/app/api/routes/webhooks.py`
- Mounted at `/webhooks` prefix via `APIRouter(prefix="/webhooks", tags=["Webhooks"])`

### Inbound Flow
1. Meta delivers webhook to `POST /webhooks/whatsapp`
2. Signature verified via `X-Hub-Signature-256` HMAC (skipped with loud warning if `WHATSAPP_APP_SECRET` unset)
3. Payload parsed; `phone_number_id` extracted from `value.metadata`
4. Organization resolved via `resolve_organization(db, phone_number_id)`
5. Inbound messages handed to `inbound_handler.handle_inbound_message(db, organization_id, parsed)`
6. Status updates handled via `inbound_handler.handle_status_update(db, parsed)`
7. Always returns `200 OK` (per Meta best practice)

### Organization Resolution (Environment-Aware)
Defined in `backend/app/services/messaging/organization_resolver.py`:

| Environment | Lookup | Fallback |
|---|---|---|
| **sandbox** | `WhatsAppIntegration` where `environment='sandbox'` AND `meta_phone_number_id` matches | `WHATSAPP_DEFAULT_ORG_ID` (logged as **SANDBOX FALLBACK ONLY**) |
| **production** | `WhatsAppIntegration` where `environment='production'` AND `meta_phone_number_id` matches | **None** — unknown numbers rejected (logged as error) |

The sandbox fallback exists so local development can run without pre-populating the `whatsapp_integrations` table. It does not establish tenant ownership; tenant resolution continues via sender phone → blind index → tenant, scoped to the resolved organization.

### Outbound
- `WhatsAppProvider.send_template(to_phone, template_name, template_params, language_code)` — sends pre-approved template messages
- `WhatsAppProvider.send_freeform_text(to_phone, body)` — sends free-form text (only within 24-hour customer service window)

---

## 6. Branching Workflow

- **Working branch**: Day-to-day work happens on a feature/working branch (e.g. `main` in this repo).
- **Deployment target**: Merges land on `deploy/deployment` branch.
- **Archive tags**: Retired local branches are preserved as annotated tags under `archive/*` (e.g. `archive/backup-deploy-deployment-ea3ca702`, `archive/sprint-7.5-payment-upload-ux`).
- **History**: The `deploy/deployment` branch is updated to point at the working branch tip when a release is cut (`git branch -f deploy/deployment main`).

---

## 7. Known Current-State Limitations (Observations)

- Rate limiting middleware (`slowapi`) is imported and configured in `main.py` but **not wired** (the three lines adding `app.state.limiter`, exception handler, and `SlowAPIMiddleware` are commented out).
- Webhook signature verification is **skipped when `WHATSAPP_APP_SECRET` is unset** (logs a warning; intended for local-only testing).
- **No committed `.env` file** exists in the repo; only `backend/.env.example` ships. Local development requires creating a root `.env` from the example.
- WhatsApp template flags (`WHATSAPP_USE_TEMPLATES`) default to `false`; template messaging is not enabled by default.
- The backup service (`pg-backup.sh`) runs on container start but is not scheduled via cron inside the container.

---

## 8. Key Files for Orientation

| Area | File |
|---|---|
| App entry point | `backend/app/main.py` |
| Configuration | `backend/app/core/config.py` |
| Database models | `backend/app/models/` |
| API routes | `backend/app/api/routes/` |
| WhatsApp webhook | `backend/app/api/routes/webhooks.py` |
| Organization resolution | `backend/app/services/messaging/organization_resolver.py` |
| Inbound message handling | `backend/app/services/messaging/inbound_handler.py` |
| WhatsApp provider | `backend/app/services/messaging/whatsapp_provider.py` |
| Base provider abstraction | `backend/app/services/messaging/base_provider.py` |
| Docker orchestration | `docker-compose.yml` |
| Reverse proxy | `Caddyfile` |
| Frontend routing | `frontend/src/routes/` |
| Frontend features | `frontend/src/features/` |

---

*End of AGENT.md — this document reflects the repository state at commit `c873a23` ("added e and f").*