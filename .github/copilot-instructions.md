# Copilot instructions for this repository

## Repository context

- This repo is a small multi-project workspace. The main app under active development is `Admin/`, which contains a FastAPI backend (`Admin/backend`) and a Vite/React frontend (`Admin/frontend`).
- Other folders in this repo (`ClaudeSpamZalo`, `sms_excel_kdeconnect`, `SendingEmail`) are separate standalone tools and are not part of the same stack as the main admin app.
- For most code changes, work inside `Admin/` and keep the Supabase/PostgreSQL schema in `Admin/supabase/migrations/` aligned with any model or API changes.

## Build, test, and validation commands

### Frontend (`Admin/frontend`)

```bash
cd Admin/frontend
npm install
npm run dev     # Vite dev server at http://localhost:5173
npm run build   # production build
```

- `package.json` does not define a lint script or a test runner.
- There is no single-test command in this repo for the frontend.
- For a quick smoke check, run the app and verify the dashboard loads through the Vite dev server.

### Backend (`Admin/backend`)

```bash
cd Admin/backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env    # update DATABASE_URL, JWT_SECRET, and related values
set DEV=1 && python run.py
```

- The API runs on `http://localhost:8000` and the OpenAPI docs are available at `/docs`.
- A minimal backend smoke check is:

```bash
curl http://localhost:8000/api/health
```

- There is no backend pytest/lint configuration in this repo; validation is currently by app startup plus health checks and manual API usage.

## High-level architecture

### Admin app

- `Admin/backend/app/main.py` creates the FastAPI app, wires CORS, registers routers, and seeds the default super admin during startup.
- `Admin/backend/app/database.py` configures SQLAlchemy and PostgreSQL connection settings; it includes Supabase-specific SSL and transaction-pooler handling.
- `Admin/backend/app/models.py` mirrors the database schema defined in `Admin/supabase/migrations/`. Schema changes are migration-driven; do not rely on ORM auto-creation for production schema updates.
- `Admin/backend/app/routers/` organizes logic by domain:
  - `auth.py`: login, password reset, JWT/session handling
  - `admins.py`: admin management and authorization rules
  - `users.py`: customer/user records
  - `licenses.py`: license creation, activation, expiry, lock/revoke flows, exports, and stats
- `Admin/backend/app/security.py` handles password hashing, JWT creation/verification, and license-generation rules.
- `Admin/backend/app/schemas.py` defines request/response validation for API payloads.
- `Admin/frontend/src/api.js` is the shared data layer for all frontend pages; it centralizes JWT storage, fetch requests, and consistent error handling.
- `Admin/frontend/src/pages/` contains the dashboard screens for authentication, admin management, customer management, and license management.
- `Admin/frontend/vite.config.js` configures the dev server and proxies `/api` traffic to the backend.

### Data and deployment model

- The app expects a PostgreSQL/Supabase database and stores configuration in `.env` files rather than hard-coded connection strings.
- `Admin/supabase/migrations/` is the source of truth for database schema; backend code is aligned to it.
- `Admin/Dockerfile` builds one container (React build served by FastAPI) and `Admin/hostless.yaml` configures the hostless.cloud deployment; the database URL and secrets are environment variables on hostless (see `Admin/README.md`).
- License rules, product categories, and account limits are configured in `Admin/backend/app/config.py`.

## Key conventions

- Keep work scoped to the `Admin/` app unless the task explicitly concerns another project in the repo.
- Use the `Admin/backend/.env` file (copied from `.env.example`) for local environment settings; do not hardcode secrets or database URLs.
- Do not assume the database is created by SQLAlchemy. The project depends on migration files in `Admin/supabase/migrations/` and the DB must already exist.
- The app uses Vietnamese labels and user-facing text in several UI and API flows. Preserve the existing language and business terminology when making changes.
- Frontend state and API calls intentionally go through `Admin/frontend/src/api.js`; prefer extending that abstraction instead of creating ad hoc fetch logic in pages.
- The default super-admin is created on backend startup via `main.py`; keep that bootstrap behavior intact when touching auth or startup logic.
- This project is a business/admin dashboard, not a generic CRUD scaffold: license lifecycle, plan limits, activation rules, and permissions are domain-specific constraints to respect during changes.
