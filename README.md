# Abodly API

Multi-tenant property management REST API built with **Django 5.2** and **Django REST Framework**.

Every resource is strictly isolated per organization via the `X-Organization-ID` header, JWT authentication (SimpleJWT), and org-scoped ViewSets. Includes Razorpay order creation & idempotent webhook handling, Cloudinary file uploads, Gemini AI maintenance request auto-triage, a dashboard summary endpoint, OpenAPI/Swagger documentation, automated `pytest` suites, GitHub Actions CI, and Render deployment configuration.

---

## Tech Stack

- **Framework:** Django 5.2, Django REST Framework 3.18
- **Auth:** `djangorestframework-simplejwt` (60 min access / 7 day rotating refresh tokens)
- **Database:** PostgreSQL (`DATABASE_URL`, e.g., Neon) with automatic SQLite fallback for local dev/CI
- **Cache / Queue Config:** Redis (`REDIS_URL`, e.g., Upstash)
- **API Docs:** `drf-spectacular` (OpenAPI 3 + Swagger UI)
- **Integrations:**
  - **Razorpay:** Order creation & HMAC-SHA256 verified webhooks
  - **Cloudinary:** Multi-tenant media/document uploads
  - **Google Gemini (`google-genai`):** `gemini-2.5-flash` maintenance request triage
  - **Brevo:** Configured via `BREVO_API_KEY`
- **Production Serving:** Gunicorn + WhiteNoise (`CompressedManifestStaticFilesStorage`)
- **Quality & CI:** `pytest`, `pytest-django`, `ruff`, GitHub Actions

---

## Project Structure

```text
abodly-api/
├── .github/
│   └── workflows/
│       └── ci.yml                  # Ruff lint + Django check + pytest CI pipeline
├── apps/
│   ├── accounts/                   # Custom email User, Organization, OrganizationMember, StaffInvite, JWT auth
│   ├── billing/                    # Invoice, Payment, Razorpay create-order action & webhook handler
│   ├── common/                     # IsOrgMember permission, OrgScopedViewSet, DashboardSummaryView, FileUploadView
│   ├── leases/                     # Tenant, Lease (auto-syncs Unit occupied/vacant status)
│   ├── maintenance/                # MaintenanceRequest + Gemini AI auto-triage preview action
│   └── properties/                 # Property, Unit
├── config/
│   ├── settings.py                 # Environment-driven Django, DRF, SimpleJWT, CORS, WhiteNoise, Spectacular config
│   ├── urls.py                     # Root URL routing, /health/, OpenAPI schema & Swagger UI
│   └── wsgi.py
├── tests/
│   ├── conftest.py                 # Reusable multi-tenant fixtures (orgs, users, JWT clients, sample records)
│   ├── test_razorpay_webhook.py    # Signature verification, payment.captured idempotency, payment.failed tests
│   └── test_tenant_isolation.py    # Missing/cross-org header checks, CRUD isolation, FK & dashboard scoping
├── build.sh                        # Render build script (install, collectstatic, migrate)
├── manage.py
├── pyproject.toml                  # Ruff lint configuration
├── pytest.ini                      # pytest-django configuration
├── render.yaml                     # Render Blueprint (web service + env vars)
└── requirements.txt
```

---

## Multi-Tenant Architecture

All protected domain endpoints enforce strict organization isolation:

1. **Authentication:** Send `Authorization: Bearer <access_token>` on all protected requests.
2. **Organization Scoping:** Send `X-Organization-ID: <org_uuid>` header on all org-scoped requests.
3. **`IsOrgMember` (`apps/common/permissions.py`):** Verifies the authenticated user has an active `OrganizationMember` record for the requested `X-Organization-ID` (returns `403 Forbidden` if missing or unauthorized) and attaches `request.organization_id`, `request.organization`, and `request.membership`.
4. **`OrgScopedViewSet` (`apps/common/viewsets.py`):** Filters every queryset by `organization_id=self.request.organization_id` (cross-org detail/update/delete requests return `404 Not Found`) and automatically stamps `organization_id` on creation.
5. **Cross-Org Foreign Key Validation:** Serializers validate that referenced related objects (`property`, `unit`, `tenant`, `lease`, `invoice`) belong to `request.organization_id` (rejecting mismatches with `400 Bad Request`).

---

## Environment Variables

Copy `.env.example` to `.env` and fill in the required values:

| Variable | Default | Description |
| --- | --- | --- |
| `DEBUG` | `False` | Enable Django debug mode (`True` for local development) |
| `SECRET_KEY` | `dev-insecure-change-me` | Django secret key (use a strong random value in production) |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated allowed hostnames |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000` | Comma-separated allowed frontend origins |
| `DATABASE_URL` | `""` (SQLite) | PostgreSQL connection URL (e.g., Neon). Falls back to `db.sqlite3` when empty |
| `REDIS_URL` | `""` | Redis connection URL (e.g., Upstash) |
| `CLOUD_NAME` | `""` | Cloudinary cloud name |
| `CLOUD_API_KEY` | `""` | Cloudinary API key |
| `CLOUD_API_SECRET` | `""` | Cloudinary API secret |
| `BREVO_API_KEY` | `""` | Brevo transactional email API key |
| `GEMINI_API_KEY` | `""` | Google Gemini API key for maintenance auto-triage |
| `RAZORPAY_KEY_ID` | `""` | Razorpay key ID |
| `RAZORPAY_KEY_SECRET` | `""` | Razorpay key secret |
| `RAZORPAY_WEBHOOK_SECRET` | `""` | Razorpay webhook HMAC-SHA256 signing secret |

---

## Local Setup

### 1. Create and activate a virtual environment

```bash
python -m venv .venv
```

- **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

### 2. Install dependencies

> **Windows note:** If Windows Device Guard blocks `.exe` wrappers (`pip.exe`, `pytest.exe`), invoke modules via `python -m <module>`.

```bash
python -m pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
```

Leave `DATABASE_URL=` blank to use local SQLite (`db.sqlite3`), or set it to your Neon PostgreSQL connection string.

### 4. Run migrations and start the server

```bash
python manage.py migrate
python manage.py createsuperuser  # optional
python manage.py runserver
```

- **Health check:** `http://127.0.0.1:8000/health/`
- **Swagger UI:** `http://127.0.0.1:8000/api/docs/`
- **OpenAPI Schema:** `http://127.0.0.1:8000/api/schema/`
- **Django Admin:** `http://127.0.0.1:8000/admin/`

---

## API Reference

All endpoints except `/health/`, `/api/schema/`, `/api/docs/`, `/api/v1/auth/register/`, `/api/v1/auth/login/`, `/api/v1/auth/refresh/`, and `/api/v1/webhooks/razorpay/` require `Authorization: Bearer <access_token>`.

Endpoints marked **Org** also require `X-Organization-ID: <org_uuid>`.

### System & Docs

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health/` | Public | Returns `{"status": "ok", "service": "abodly-api"}` |
| `GET` | `/api/schema/` | Public | OpenAPI 3 schema |
| `GET` | `/api/docs/` | Public | Interactive Swagger UI |

### Auth (`apps/accounts/`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register/` | Public | Atomically creates `User`, `Organization` (unique slug), and `owner` membership; returns `user`, `organization`, and JWT `tokens` (`access`, `refresh`) |
| `POST` | `/api/v1/auth/login/` | Public | Obtain SimpleJWT `access` and `refresh` tokens (`email`, `password`) |
| `POST` | `/api/v1/auth/refresh/` | Public | Rotate and refresh JWT tokens |
| `GET` | `/api/v1/auth/me/` | JWT | Returns authenticated user profile with nested `memberships` |

### Dashboard & Uploads (`apps/common/`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/dashboard/summary/` | Org | Aggregated KPIs: `properties`, `units` (`total`, `occupied`, `vacant`, `maintenance`, `occupancy_rate`), `tenants`, `leases.active`, `maintenance` (`open`, `in_progress`, `urgent`), and `billing` (`total_invoiced`, `total_collected`, `total_pending`, `unpaid_invoices_count`, `overdue_invoices_count`) |
| `POST` | `/api/v1/uploads/` | Org | Multipart upload (`file`, optional `folder` in `maintenance \| leases \| tenants \| misc`, max 10 MB) to Cloudinary under `abodly/{org_id}/{folder}`. Returns `201` with `url`, `public_id`, `resource_type`, `format`, `bytes` |

### Properties & Units (`apps/properties/`)

| Method | Path | Auth | Query Filters | Description |
| --- | --- | --- | --- | --- |
| `CRUD` | `/api/v1/properties/` | Org | — | Manage properties (includes read-only `unit_count`) |
| `CRUD` | `/api/v1/units/` | Org | `?property_id=`, `?status=` | Manage units (validates `property` belongs to org) |

### Tenants & Leases (`apps/leases/`)

| Method | Path | Auth | Query Filters | Description |
| --- | --- | --- | --- | --- |
| `CRUD` | `/api/v1/tenants/` | Org | — | Manage tenants (`unique_together: (organization, email)`) |
| `CRUD` | `/api/v1/leases/` | Org | `?status=`, `?unit_id=`, `?tenant_id=` | Manage leases (`end_date > start_date`, `rent_due_day` 1–28). Auto-marks unit `occupied` when `active`, and `vacant` when transitioning to `expired`/`terminated` with no other active lease |

### Maintenance (`apps/maintenance/`)

| Method | Path | Auth | Query Filters | Description |
| --- | --- | --- | --- | --- |
| `CRUD` | `/api/v1/maintenance-requests/` | Org | `?status=`, `?priority=`, `?category=`, `?unit_id=`, `?tenant_id=` | Manage maintenance requests. Auto-sets `resolved_at` when transitioning to `resolved` or `closed` |
| `POST` | `/api/v1/maintenance-requests/triage/` | Org | — | Human-in-the-loop Gemini AI preview (`title`, `description`). Returns `{"category", "priority", "reasoning"}` without creating a DB record |

### Billing & Razorpay (`apps/billing/`)

| Method | Path | Auth | Query Filters | Description |
| --- | --- | --- | --- | --- |
| `CRUD` | `/api/v1/invoices/` | Org | `?status=`, `?lease_id=`, `?tenant_id=` | Manage invoices (`unique_together: (organization, invoice_number)`) |
| `POST` | `/api/v1/invoices/{id}/create-order/` | Org | — | Creates a Razorpay order for the remaining balance (`amount_due - amount_paid` in paise), saves `razorpay_order_id`, and returns `order_id`, `amount`, `currency`, `key_id`, `invoice_id`, `invoice_number` |
| `CRUD` | `/api/v1/payments/` | Org | `?status=`, `?invoice_id=` | Manage/inspect payments |
| `POST` | `/api/v1/webhooks/razorpay/` | Signature | — | Verifies `X-Razorpay-Signature` (HMAC-SHA256 against `RAZORPAY_WEBHOOK_SECRET`). Idempotently processes `payment.captured`, `order.paid`, and `payment.failed` events, updating `Payment`, `Invoice.amount_paid`, `Invoice.status` (`paid` / `partial`), and `paid_at` |

---

## Data Models Summary

- **`accounts.User`** — UUID PK, unique `email` (`USERNAME_FIELD`), `full_name`, `phone`, `is_active`, `is_staff`, timestamps
- **`accounts.Organization`** — UUID PK, `name`, unique `slug`, `currency` (`INR`), `timezone` (`Asia/Kolkata`), `is_active`, timestamps
- **`accounts.OrganizationMember`** — UUID PK, `organization`, `user`, `role` (`owner \| admin \| staff \| tenant`), `is_active`, `joined_at`
- **`accounts.StaffInvite`** — UUID PK, `organization`, `email`, `role`, unique UUID `token`, `invited_by`, `status` (`pending \| accepted \| expired \| revoked`), `expires_at`, `is_expired()`
- **`properties.Property`** — UUID PK, `organization`, address fields, `property_type` (`residential \| commercial \| mixed`), `total_units`
- **`properties.Unit`** — UUID PK, `organization`, `property`, `unit_number`, `floor`, `bedrooms`, `bathrooms`, `area_sqft`, `monthly_rent`, `deposit_amount`, `status` (`vacant \| occupied \| maintenance`)
- **`leases.Tenant`** — UUID PK, `organization`, optional `user`, `full_name`, `email`, `phone`, `emergency_contact`, `id_document_url`
- **`leases.Lease`** — UUID PK, `organization`, `unit`, `tenant`, `start_date`, `end_date`, `monthly_rent`, `deposit_amount`, `rent_due_day`, `status` (`draft \| active \| expired \| terminated`), `agreement_url`
- **`maintenance.MaintenanceRequest`** — UUID PK, `organization`, `unit`, optional `tenant`, optional `assigned_to`, `title`, `description`, `category`, `priority`, `status`, `image_url`, `estimated_cost`, `actual_cost`, `resolved_at`
- **`billing.Invoice`** — UUID PK, `organization`, `lease`, `tenant`, `invoice_number`, billing period & due dates, `amount_due`, `amount_paid`, `status` (`draft \| unpaid \| partial \| paid \| overdue \| void`), indexed `razorpay_order_id`, `notes`, `paid_at`
- **`billing.Payment`** — UUID PK, `organization`, `invoice`, `amount`, `method` (`razorpay \| cash \| bank_transfer \| upi \| other`), `status` (`pending \| captured \| failed \| refunded`), `razorpay_order_id`, unique nullable `razorpay_payment_id`, `failure_reason`, `paid_at`

---

## Testing & Linting

```bash
# Lint with Ruff
python -m ruff check .

# Django system check
python manage.py check

# Run test suite
python -m pytest
```

> **Tip:** If `DATABASE_URL` in `.env` points to a remote Neon database, tests will run slower and may warn on teardown if another session is connected. To run tests locally against fast in-memory SQLite, temporarily set `DATABASE_URL=""` in your shell before running `python -m pytest`.

### Test Coverage

- `tests/test_tenant_isolation.py`
  - Missing `X-Organization-ID` header returns `403`
  - Cross-org `X-Organization-ID` header returns `403`
  - `org_b` cannot list, retrieve (`404`), update (`404`), or delete (`404`) `org_a`'s `Property`, `Unit`, `Tenant`, `Lease`, `MaintenanceRequest`, or `Invoice`
  - `org_b` cannot attach a `Unit` to `org_a`'s `Property` (`400`)
  - `GET /api/v1/dashboard/summary/` aggregates are strictly org-scoped
- `tests/test_razorpay_webhook.py`
  - Missing or invalid `X-Razorpay-Signature` returns `400`
  - `payment.captured` records payment, marks invoice `paid`, sets `paid_at`, and is idempotent on duplicate delivery
  - `payment.failed` records failed payment with `failure_reason`

---

## CI/CD

GitHub Actions (`.github/workflows/ci.yml`) runs on every `push` and `pull_request` to `main` using Python 3.12 and SQLite:

1. `python -m ruff check .`
2. `python manage.py check`
3. `python -m pytest`

---

## Deployment on Render

The repository includes a ready-to-use Render Blueprint (`render.yaml`) and build script (`build.sh`):

- **Runtime:** Python (`free` plan, `singapore` region)
- **Build Command:** `./build.sh` (installs requirements, runs `collectstatic --no-input`, runs `migrate`)
- **Start Command:** `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`
- **Health Check Path:** `/health/`
- **Static Files:** Served via WhiteNoise (`CompressedManifestStaticFilesStorage` when `DEBUG=False`)

Ensure `build.sh` has executable permission in Git before deploying:

```bash
git update-index --chmod=+x build.sh
```

Set all `sync: false` environment variables listed in `render.yaml` in the Render dashboard (`DEBUG` is pre-configured to `"False"`).
