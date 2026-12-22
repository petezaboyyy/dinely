# Dinely - QR Restaurant Ordering System

Multi-tenant restaurant ordering app (Vue, Python, Supabase PostgreSQL).

Group project, Modern Application Development, Chiang Mai University, 5-person team, Mar 2026.

Original repository by [Eakkapoom-Name](https://github.com/Eakkapoom-Name). This is a portfolio copy published without the original commit history.

## My part (Jakkarin Haisok)

- Python endpoint that generates a QR code per table, and the Vue table management pages that display it so customers can scan to open that table's menu
- Google Sign-In and role-based access for admin, kitchen and cashier pages
- Backend application configuration
- Authentication request/response schemas
- Password hashing with bcrypt
- Timezone utility

## Tech stack

- Frontend: Vue 3, Vite, Vue Router, Pinia, Tailwind CSS
- Backend: Python 3.10, FastAPI, Pydantic v2, supabase-py
- Database: Supabase PostgreSQL, with SQL migrations in `supabase/migrations/`
- Authentication: JWT, Google OAuth 2.0, CSRF protection
- Tooling: Docker Compose for local development, Vercel for deployment

## How to run

You need Docker, the Supabase CLI and your own Supabase project.

1. Copy the environment template: `cp .env.example .env`
2. Fill in `.env`. The backend needs at least `SUPABASE_PROJECT_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `JWT_SECRET_KEY` and `ALLOWED_ORIGINS`. Google Sign-In also needs `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
3. Apply the database schema: `supabase db push --remote="<your SUPABASE_DB_URL>"`
4. Build and start both services: `sh run.sh`
5. Open the app at http://localhost:8080. The API docs are at http://localhost:56733/api/docs.

---

The original team README follows.

# Food Ordering System

## Team: (25cs212g10) TaskFailedSuccessfully
### Project: 4 ระบบสั่งอาหาร (Food Ordering System)
**Group ID:** 25cs212g10
**Mentor:** พี่ดร.โสภณ (66)

---

> **Status:** v3.0.5, deployed on Vercel (Singapore `sin1` region) + Supabase. The backend was migrated from SQLAlchemy/asyncpg to `supabase-py` talking directly to PostgREST; there is no local Postgres and no ORM. Releases v3.0.1 through v3.0.5 harden multi-tenant security and close the findings of the follow-up scans.

### Tech Stack:
- **Frontend:** Vue 3, Vite, Vue Router, Pinia, Tailwind CSS, Axios, vue-cookies, jwt-decode
- **Backend:** FastAPI, supabase-py (async PostgREST client), Pydantic v2, HTTPX, Gunicorn, Uvicorn
- **Database:** Supabase managed PostgreSQL, accessed over PostgREST (no ORM); schema managed with the Supabase CLI
- **Authentication:** JWT (python-jose, PyJWT), Google OAuth 2.0 (Authlib), LINE Login, CSRF Protection
- **Deployment:** Vercel (Serverless, `sin1`), Docker Compose (Local Development)
- **Other:** QR Code Generation (qrcode), Supabase Storage (Image Upload), Pillow (Image Processing)

### Members:

#### Yuwadee Sudjai (ยุวดี สุดใจ)
- **GitHub ID:** [Mfei66](https://github.com/mfei66)
- **Role:** Frontend

#### Natthanicha Sompao (ณัฐณิชา สมเป้า)
- **GitHub ID:** [Fi11Ter](https://github.com/Fi11Ter)
- **Role:** Frontend

#### Komphon Burutsri (คมภณ บุรุษศรี)
- **GitHub ID:** [jayenzf](https://github.com/jayenzf)
- **Role:** Backend

#### Jakkarin Haisok (จักรินทร์ หายโศก)
- **GitHub ID:** [petezaboyyy](https://github.com/petezaboyyy)
- **Role:** Backend

#### Eakkapoom Mapeng (เอกภูมิ ม้าเพ็ง)
- **GitHub ID:** [Eakkapoom-Name](https://github.com/Eakkapoom-Name)
- **Role:** Fullstack

---

## System Architecture

The application is composed of two Docker Compose services (frontend, backend) plus a managed Supabase database:

*   **Frontend**: A Single Page Application (SPA) built with Vue 3 and Vite. It serves the user interface and communicates with the backend via RESTful API calls. All API requests are prefixed with `/api` and proxied through Vite in development or routed via `vercel.json` in production.
*   **Backend**: A Python-based REST API built with FastAPI. It handles data persistence, business logic, authentication (JWT + Google OAuth + LINE Login), and CSRF protection via custom middleware.
*   **Database**: Supabase managed PostgreSQL, accessed exclusively over PostgREST via the async `supabase-py` client (no SQLAlchemy/ORM). Row Level Security is enabled on every table; the backend reaches the data with the Supabase **service-role key** server-side. Schema lives in `supabase/migrations/*.sql`, applied with `supabase db push`. There is no local Postgres container: every environment uses the same managed Supabase instance.

## Local Development Setup

The project runs in a containerized environment using Docker Compose.

### 1. Environment Configuration

Copy the example configuration file and update the values with your credentials.

```bash
cp .env.example .env
```

### 2. Service Initialization

Execute the initialization script to build and start the `fastapi` and `frontend` services (both read `.env`). The backend connects to the managed Supabase database over PostgREST; there is no local Postgres container to start.

```bash
./run.sh
```

### 3. Access Points

*   **Frontend**: `http://localhost:8080`
*   **Backend API**: `http://localhost:56733`
*   **API Documentation (Swagger)**: `http://localhost:56733/api/docs` (Direct) or `http://localhost:8080/api/docs` (Proxied)

### 4. Database Migrations

Schema changes are managed with the Supabase CLI. Migration files live in `supabase/migrations/*.sql`.

```bash
# Apply all pending migrations to the project at $SUPABASE_DB_URL
# (Supabase CLI 3.x; add --dry-run first to list what would be applied)
supabase db push --remote="$SUPABASE_DB_URL"

# Create a new migration file
supabase migration new <description>
```

> `SUPABASE_DB_URL` is used **only** by the Supabase CLI for migrations; it is not read at runtime. Use the session-pooler connection string (port `5432`), not the transaction pooler (`6543`), or `supabase db push` will fail. Supabase CLI 3.x takes the URL as `--remote=<url>` (`--db-url` is gone), and run through `npx` it echoes the full URL, password included, to the terminal.

## Deployment (Vercel)

The application is configured for deployment on the Vercel platform. The `vercel.json` routes `/api/*` requests to the FastAPI backend and serves the Vue SPA for all other paths.

1.  **Install Vercel CLI**:
    ```bash
    npm i -g vercel
    ```

2.  **Login**:
    ```bash
    vercel login
    ```

3.  **Link the project** (first time only):
    ```bash
    vercel link
    ```

4.  **Deploy to production**:
    ```bash
    vercel --prod
    ```

> Pushing to `main` does not deploy; run `vercel --prod` after each push. A plain `vercel` makes a Preview build, and Preview deployments have no database variables, so they fail at runtime.

### Configuration Requirements

Set the following environment variables in the Vercel Project Dashboard:

*   `SUPABASE_PROJECT_URL`: Supabase project URL, the backend's PostgREST endpoint and image storage host. **Required** (a missing value makes every API call return 500).
*   `SUPABASE_SERVICE_ROLE_KEY`: Service-role key the backend uses to reach PostgREST (bypasses RLS server-side). **Required**.
*   `SUPABASE_API_KEY`: Supabase anon/public key (image storage).
*   `SUPABASE_DB_URL`: Connection string used **only** by `supabase db push` (not read at runtime). Use the session pooler, port `5432`.
*   `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`: Google OAuth credentials.
*   `LINE_APP_ID` / `LINE_APP_SECRET`: LINE Login credentials.
*   `JWT_SECRET_KEY`: Signing key for every JWT. **Required**: the app refuses to start if it is unset, empty, or a known placeholder.
*   `ALLOWED_ORIGINS`: Comma-separated list of exact CORS origins, e.g. `https://<your-project>.vercel.app`. **Required**; `*` is refused.
*   `SECRET_KEY`: Optional and currently unused; no code reads it.
*   `APP_ENV`: Set to `production`.
*   `VITE_API_BASE_URL`: Set to `https://<your-project>.vercel.app/api`.
*   `FRONTEND_LOGIN_SUCCESS_URI`: Set to `https://<your-project>.vercel.app/login-success`.
*   `FRONTEND_LOGIN_FAILURE_URI`: Set to `https://<your-project>.vercel.app/staff/login?error=oauth`.
*   `GOOGLE_OAUTH_REDIRECT_URI`: Set to `https://<your-project>.vercel.app/api/google/auth`.
*   `LINE_OAUTH_REDIRECT_URI`: Set to `https://<your-project>.vercel.app/api/line/auth`.

Build settings are overridden by `vercel.json` and do not require manual configuration.

## Authentication

Authentication is implemented using JSON Web Tokens (JWT) and OAuth 2.0 with CSRF protection middleware.

*   **Staff Authentication**: Sign in with Google, then pick a role (**Admin**, **Kitchen**, or **Cashier**) and enter that staff account's username and password. The LINE Login button is currently disabled on the login page. Staff JWT is stored in a `jwt` cookie.
*   **Customer Authentication**: QR code-based session. Customers scan a table-specific QR code which creates a JWT session stored in a `jwt_customer` cookie. No login required.
*   **CSRF Protection**: All mutating requests (POST, PUT, PATCH, DELETE) require an `X-CSRF-Token` header that matches the token embedded in the JWT payload. Staff and customer sessions are fully separated: staff uses the `jwt` + `csrf_token` cookies, customers use `jwt_customer` + `csrf_token_customer`, and the frontend tags each request with an `X-Dinely-Session` header so the middleware validates against the matching session.

### OAuth Redirect URIs

*   **Google OAuth**:
    *   Local: `http://localhost:8080/api/google/auth`
    *   Production: `https://<your-project>.vercel.app/api/google/auth`
*   **LINE Login**:
    *   Local: `http://localhost:8080/api/line/auth`
    *   Production: `https://<your-project>.vercel.app/api/line/auth`

## API Endpoints

The backend exposes the following router groups (all prefixed with `/api`):

| Router | Description |
|---|---|
| Auth | Google OAuth, LINE Login, JWT login, QR customer login, logout |
| Restaurant Settings | Store name, open/close hours, tax %, service charge % |
| Menu Items | CRUD for menu items with add-ons (JSONB), image upload, recommended items |
| Categories | Menu categories management |
| Staff | Staff account & role management |
| Cart Items | Customer cart operations (add, update, remove) |
| Customers | Customer session management |
| Tables | Table CRUD, status management, QR code generation |
| Orders | Order lifecycle (create, status transitions, payment) |
| Order Items | Individual order item status management (PREPARING → FINISHED) |
| Daily Item Performance | Per-item sales analytics |
| Daily Business Stats | Daily revenue, order count, and business statistics |

## Dependency Management

Dependencies are managed separately for each service:

*   **Frontend**: `npm install` (within `frontend/` directory)
*   **Backend**: `pip install -r requirements.txt` (within `fastapi/` directory)

## Notes

- The system supports **multi-store architecture** where each staff account is scoped to their own store.
- Table status follows a state machine: **FREE → PENDING → PREPARING → WAITING_FOR_PAYMENT → FREE**.
- Kitchen Display System (KDS) allows kitchen staff to manage order items with **PREPARING → FINISHED** status flow.
- Cashier can view table statuses, process payments, and manage the order lifecycle.
- Customer-facing pages are **mobile-optimized** with QR code entry for table sessions.
- Menu items support **add-ons** stored as JSONB (key-value pairs of addon name → price).
- The admin dashboard includes **business analytics** with daily revenue and per-item performance tracking.
- Restaurant settings allow configuring **tax percentage** and **service charge percentage** per store.
