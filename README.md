# Purse TIME API

Django 6 + Django REST Framework + Strawberry GraphQL backend for the Purse TIME CMS & handbag showroom (`purse-time-cms`).

## Stack
- **Database**: PostgreSQL (`psycopg[binary]` + `dj-database-url`)
- **Authentication & RBAC**: JWT (`djangorestframework-simplejwt`) with `admin`, `editor`, and `viewer` roles
- **REST API**: `/api/*` with automatic `camelCase` JSON rendering/parsing & OpenAPI Swagger UI (`/api/docs/`)
- **GraphQL**: Strawberry GraphQL at `/graphql` (`products`, `product`, `page`, `globalElements`, `siteSettings`)
- **Media & Font Uploads**: Local `MEDIA_ROOT` in dev or S3 / Cloudflare R2 via `django-storages` (`STORAGE_BACKEND=s3`)

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Update DATABASE_URL in .env to match your local PostgreSQL instance
python manage.py migrate
python manage.py seed_showroom
python manage.py runserver 8000
```

## Demo Accounts (created by `seed_showroom`)
- **Admin** (full access + Custom JS): `admin@pursetime.example.com` / `admin1234`
- **Editor** (content/catalog/media): `editor@pursetime.example.com` / `editor1234`
- **Viewer** (read-only): `viewer@pursetime.example.com` / `viewer1234`

## Key Endpoints
- Health: `GET http://127.0.0.1:8000/api/health`
- Swagger Docs: `http://127.0.0.1:8000/api/docs/`
- GraphQL / GraphiQL: `http://127.0.0.1:8000/graphql`
- Auth: `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/auth/me`

## Verification

```powershell
python manage.py check
python manage.py test
```
