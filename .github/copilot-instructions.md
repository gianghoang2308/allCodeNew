# Copilot instructions for this repository

## Repository scope

- This repo is a multi-project workspace. Most feature work belongs in `Admin/`.
- `Admin/backend` is a FastAPI + SQLAlchemy service for the license admin dashboard.
- `Admin/frontend` is a Vite + React app for the admin UI.
- Other folders such as `ClaudeSpamZalo`, `sms_gateway_tool`, and `SendingEmail` are separate tools and are not part of the same app stack unless the task explicitly calls for them.

## Build, test, and validation commands

### Frontend (`Admin/frontend`)

```bash
cd Admin/frontend
npm install
npm run dev      # http://localhost:5173
npm run build    # production bundle
```

- There is no dedicated frontend lint or test script in `package.json`.
- For quick validation, run `npm run build` and smoke-test the app in the Vite dev server.

### Backend (`Admin/backend`)

```bash
cd Admin/backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# edit .env: DATABASE_URL, JWT_SECRET, DEFAULT_ADMIN_PASSWORD, FRONTEND_URL, CORS_ORIGINS
set DEV=1 && python run.py   # http://localhost:8000
```

- API docs are available at `http://localhost:8000/docs`.
- Minimal smoke check:

```bash
curl http://localhost:8000/api/health
```

### Automated backend tests

```bash
cd Admin/backend
.venv\Scripts\python -m pytest tests
```

Single-test example:

```bash
cd Admin/backend
.venv\Scripts\python -m pytest tests/test_smoke.py -k "login_ok_and_me"
```

- The project includes backend pytest coverage in `Admin/backend/tests/`.
- SQLite is only a dev/test fallback; production must use PostgreSQL/Supabase and is enforced via config checks.

## High-level architecture

### Admin app

- `Admin/backend/app/main.py` creates the FastAPI app, wires CORS, registers routers, and seeds the default super-admin during startup.
- `Admin/backend/app/database.py` configures SQLAlchemy and the database connection, including Supabase SSL and transaction-pooler handling.
- `Admin/backend/app/config.py` is the central environment-driven config: database URL, JWT settings, default admin values, product definitions, plans, and CORS.
- `Admin/backend/app/routers/` groups the API by domain:
  - `auth.py`: login, JWT/session handling, password reset flows
  - `admins.py`: admin management and authorization rules
  - `users.py`: customer/user records
  - `licenses.py`: key generation, activation, expiry, lock/revoke flows, exports, and logs
- `Admin/backend/app/security.py` contains password hashing, JWT creation/verification, and license-generation rules.
- `Admin/backend/app/schemas.py` defines request/response validation contracts for the API.
- `Admin/backend/app/models.py` matches the database schema used by the app.

### Frontend

- `Admin/frontend/src/api.js` is the shared data layer; it centralizes JWT storage, fetch logic, and consistent JSON/error handling. Prefer it over ad hoc fetch code in page components.
- `Admin/frontend/src/pages/` contains the dashboard screens for login, forgot password, admin management, customer records, and license operations.
- `Admin/frontend/src/App.jsx` decides which screen/tab to render based on auth state and the reset-password hash flow.
- `Admin/frontend/vite.config.js` proxies `/api/*` traffic to the backend during local development.

### Data and deployment model

- The app expects PostgreSQL/Supabase; schema is managed via migration files in `Admin/supabase/migrations/`.
- `Admin/supabase/migrations/` is the source of truth for the schema. Do not assume SQLAlchemy auto-creates tables in production.
- Deployment is a single-container setup: `Admin/Dockerfile` serves the built React frontend and the FastAPI backend from the same app process.
- `Admin/hostless.yaml` configures the deployment environment and expects env vars such as `DATABASE_URL`, `JWT_SECRET`, `DEFAULT_ADMIN_PASSWORD`, and `FRONTEND_URL` to be supplied by the hosting platform.

## Key conventions

- Keep work inside `Admin/` unless the task explicitly concerns another project in the repo.
- Use environment variables from `Admin/backend/.env` (copied from `.env.example`); do not hardcode database URLs, secrets, or hostnames.
- Preserve the project’s business rules: license lifecycle, product types, plan limits, machine-binding logic, and permissions are domain-specific and should not be treated as generic CRUD.
- Keep `Admin/backend/app/config.py`, `Admin/frontend/src/api.js`, and the migration files in `Admin/supabase/migrations/` aligned whenever product names, plans, or validation rules change.
- The default super-admin is created on backend startup in `main.py`; keep that bootstrap behavior intact when touching auth or startup logic.
- Prefer existing abstractions over new fetch logic: frontend state and API calls should go through `src/api.js`; backend routes should remain organized by domain in `app/routers/`.
- Use the app’s Vietnamese labels and terminology (`Zalo`, `SMS`, `Email`, `Super Admin`, etc.) when making user-visible changes.
- SQLite is only for local testing and must be explicit via `ALLOW_SQLITE=1`; do not rely on it for production work.

## Working style for this repo

- If a change affects the database schema, update the matching migration and keep the backend model/config in sync.
- When a bug spans the frontend and backend, trace the request through `src/api.js` and the matching router/service rather than patching only one side.
- For auth/password-reset changes, preserve the existing startup bootstrap and token invalidation behavior.
- For deployment or reverse-proxy concerns, keep the hostless single-container behavior in mind: `/api/*` should remain API-only and the frontend should be served from the built static bundle.
