# AGENTS.md

This file provides guidance to AI coding agents when working with code in this repository.

Current release: **v3.0.5**. Backend runs on `supabase-py`/PostgREST (migrated off SQLAlchemy/asyncpg). `main` holds the released version. v3.0.1 (August 2026) is the multi-tenant security hardening. v3.0.2 is a follow-up pass fixing the findings that hardening missed: fail-closed configuration, session token delivery, table join authentication, add-on pricing, client writes into the financial record, payment-state mass assignment, cross-tenant account lookup, staff session revocation, error disclosure, and order tampering and dead code. v3.0.3 carries the checklist follow-ups and the `.env.example` and git-secret refresh.

v3.0.4 (September 2026) fixes the findings of a fresh two-stage scan of `bd87767`: information disclosure, customer session liveness, local QR rendering and non-writable session tokens, the debug surface and admin bootstrap, upload content type, input validation, OAuth provider binding and hardening, rate limiting, checklist follow-ups, and the gaps a final review found. Migrations `0008` through `0012` belong to it and are applied. One finding from that scan is accepted by design: a free table is opened by its printed `qr_token` alone, because self-seating by scanning the sticker is the intended product flow (decided 2026-09-30); rate limiting and backend-only QR rendering bound the exposure. v3.0.5 fixes the eleven further findings a follow-up re-scan (`docs/SECURITY-RESCAN-2026-09-02.md`, local only) recorded in code v3.0.4 did not touch, and records the self-seating decision. Its database fixes are migrations `0013` (the `cancel_order` status guard and the `tables` row lock that serialises `checkout_table` and `make_order`), `0014` (item performance booked at the charged amount) and `0015` (`kitchen_done` brought into the same lock order), all applied to the live project.

The audit and re-scan records are kept locally under `docs/`, which is gitignored and not carried in the repository. Backend tests live in `fastapi/tests/` and run with `pytest` from `fastapi/`; they use an in-process fake for PostgREST and never touch the live project. `pytest` and `pytest-asyncio` are not in `fastapi/requirements.txt` and have to be installed into the virtualenv by hand.

## Development Commands

### Local Development (Docker)

```bash
# Start all services (Supabase-backed, no local Postgres)
./run.sh
```

Access points:
- Frontend: `http://localhost:8080`
- Backend API: `http://localhost:56733`
- Swagger UI: `http://localhost:8080/api/docs`

### Frontend (Vue 3 + Vite)

```bash
cd frontend
npm install      # or bun install
npm run dev      # dev server on :8080
npm run build    # production build
```

### Backend (FastAPI)

```bash
cd fastapi
pip install -r requirements.txt

# Run directly (development)
uvicorn main:app --reload --port 56733

# Run via gunicorn (production-like)
gunicorn -c gunicorn.config.py main:app
```

### Database Migrations (Supabase CLI)

```bash
# Apply all pending migrations to the project at $SUPABASE_DB_URL
# (Supabase CLI 3.x; add --dry-run first to list what would be applied)
supabase db push --remote="$SUPABASE_DB_URL"

# Create a new migration file
supabase migration new <description>
```

Supabase CLI 3.x dropped `--db-url`; the connection string goes in `--remote=<url>`. When the CLI runs through `npx`, the `npm notice run` line echoes every argument, so the full URL, database password included, lands in the terminal. Treat the password as exposed after such a run.

### Deployment (Vercel)

```bash
vercel          # first deploy
vercel --prod   # re-deploy
```

Deployment is pinned to the Singapore region (`sin1`) via `vercel.json`.

## Architecture

This is a **multi-store food ordering SaaS** with three services orchestrated by Docker Compose:

```
Frontend (Vue 3 SPA, :8080)  ->  Backend (FastAPI, :56733)  ->  PostgreSQL
```

All API calls use the `/api` prefix. In development, Vite proxies `/api` to the FastAPI container (`http://fastapi:8080`). In production on Vercel, `vercel.json` handles the same routing.

### Backend (`fastapi/`)

- **Entry point**: `main.py`, imports `fastapi_app` from `app/__init__.py` and registers all routers.
- **App factory**: `app/__init__.py`, creates the FastAPI instance, adds CORS and the custom `JWTAndCSRFMiddleware`, registers the auth router.
- **Settings**: `app/config.py`, pydantic-settings reads `.env`.
- **Database**: `app/supabase_client.py`, shared async supabase-py client (`AsyncClient`) plus the `eq_store_id()` helper, which translates `store_id=None` into an `IS NULL` filter (a bare `.eq("store_id", None)` sends the literal string `"None"` to PostgREST and 500s). All routers take `sb: SB` and call `sb.table(...)` / `sb.rpc(...)` directly against PostgREST. RLS is enabled on every table; the backend reaches data with the service-role key server-side. Schema lives in `supabase/migrations/*.sql`, applied via `supabase db push` (session pooler, port `5432`).
- **Schemas**: `app/schemas/schemas.py`, all Pydantic v2 request/response schemas in one file.
- **Routers**: one file per domain in `app/routers/`, all mounted with `/api` prefix.
- **Auth**: `app/routers/auth.py` uses `auth.register_routes()` pattern. JWT tokens stored in `jwt` (staff) and `jwt_customer` (customer) cookies. CSRF token embedded in JWT payload; all mutating requests must send `X-CSRF-Token` header. Both session kinds are re-validated against the database on every request, not trusted from the JWT alone: `_assert_staff_session_live` compares `token_version`, `_assert_customer_session_live` requires the customer row to still be active and its `session_token` to still match the table's.
- **Rate limiting**: `app/utilities/rate_limit.py` fronts `POST /api/login/local` and `POST /api/qr` (the token travels in the JSON body, never the URL). The counter is the `rate_limits` table and the `consume_rate_limit` function, not process memory, because Vercel runs several instances that share nothing else. Bucket keys are hashed, so no username or printed QR token is stored in the clear. It fails open by design: an unreachable limiter logs and lets the request through.

### Frontend (`frontend/`)

- **Entry**: `src/main.js`, mounts Vue with Pinia, Vue Router, vue-cookies.
- **API client**: `src/services/api.js`, Axios instance with a request interceptor that reads the CSRF token from the JWT cookie and attaches it as `X-CSRF-Token` on every mutating request. `src/api.js` is a legacy client; prefer `src/services/api.js`.
- **Router**: `src/router/index.js`, route guard enforces role-based access (`admin` = full access, `cashier` = `/table` + `/checkout`, `kitchen` = `/kitchen`). Staff token stored in `localStorage` as `staff_token` and `role`.
- **Stores**: Three Pinia stores: `staff.js` (auth, role), `customer.js` (cart, table, active order), `cache.js` (shared cache).
- **Views split**: `src/views/customer/` (mobile-optimized, QR entry) and `src/views/staff/` (three role modules: Admin, KDS/Kitchen, Cashier).

### Multi-Store Isolation

Every database table (except `Store` itself) has a `store_id` foreign key. All queries must filter by `store_id` derived from the authenticated staff's JWT. Customers are implicitly scoped because their session is tied to a `table_id` which belongs to a store.

### State Machines

- **Table status**: `FREE -> PENDING -> PREPARING -> WAITING_FOR_PAYMENT -> FREE`
- **Order status**: `pending -> paid | cancelled`
- **Order item kitchen status**: `PREPARING -> FINISHED`

### Image Storage

In production, images are uploaded to Supabase Storage via `app/utilities/upload.py`. Locally, files are served from `fastapi/static/uploads/`.

## Key Environment Variables

See `.env.example` for all variables. Critical ones:

| Variable | Purpose |
|---|---|
| `SUPABASE_PROJECT_URL` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Service-role key used by the backend to bypass RLS |
| `SUPABASE_DB_URL` | Supabase connection string (only for `supabase db push`, not read at runtime) |
| `JWT_SECRET_KEY` | **Required, no fallback.** Signing key for all JWT tokens. The app refuses to start if it is unset, empty, or a known placeholder |
| `ALLOWED_ORIGINS` | **Required, no fallback.** Comma-separated or JSON list of exact CORS origins. `*` is refused: the API sends credentials, so a wildcard is reflected back as the caller's own origin |
| `SECRET_KEY` | Optional and currently unused. No code path reads it; CSRF tokens are generated per session in `utilities/auth.py` and carried inside the JWT |
| `APP_ENV` | Set in `.env.example` and on Vercel, but **read by no Python code**. It does not enable any production hardening |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Google OAuth |
| `LINE_APP_ID` / `LINE_APP_SECRET` | LINE Login |
