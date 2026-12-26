# Purse TIME API

Django 6 + Django REST Framework + Strawberry GraphQL backend for the Purse TIME CMS & handbag showroom (`purse-time-cms`).

## Stack
- **Database**: PostgreSQL (`psycopg[binary]` + `dj-database-url`)
- **Authentication & RBAC**: JWT (`djangorestframework-simplejwt`) with `admin`, `editor`, and `viewer` roles
- **REST API**: `/api/*` with automatic `camelCase` JSON rendering/parsing & OpenAPI Swagger UI (`/api/docs/`)
- **GraphQL**: Strawberry GraphQL at `/graphql` (`products`, `product`, `page`, `globalElements`, `siteSettings`)
- **Media & Font Uploads**: Local `MEDIA_ROOT` in dev or AWS S3 (+ optional CloudFront CDN) via `django-storages` (`STORAGE_BACKEND=s3`)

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

## AWS S3 Media Storage Setup

1. **Create an S3 bucket** (e.g. `purse-time-media`) with **ACLs disabled (Bucket owner enforced)** — the API never sends object ACLs (`default_acl=None`).
2. **Public delivery (choose one):**
   - **Recommended — CloudFront CDN:** Keep S3 "Block all public access" **ON**, attach a CloudFront distribution using Origin Access Control (OAC), and set `AWS_S3_CUSTOM_DOMAIN=media.yourdomain.com` (or your `*.cloudfront.net` domain).
   - **Direct public S3 bucket:** Allow public `s3:GetObject` on `arn:aws:s3:::purse-time-media/uploads/*` and leave `AWS_S3_CUSTOM_DOMAIN` blank.
3. **Configure bucket CORS** (required for `@font-face` custom fonts, `<video>` seeking, and direct browser presigned uploads):
   ```json
   [
     {
       "AllowedOrigins": [
         "https://your-storefront-domain.com",
         "https://your-admin-domain.com",
         "http://localhost:5173"
       ],
       "AllowedMethods": ["GET", "HEAD", "PUT"],
       "AllowedHeaders": ["*"],
       "ExposeHeaders": ["ETag", "Content-Length", "Accept-Ranges", "Content-Range"],
       "MaxAgeSeconds": 3600
     }
   ]
   ```
4. **IAM least-privilege policy** (attach to your API IAM user or EC2/ECS/App Runner role):
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
         "Resource": "arn:aws:s3:::purse-time-media/uploads/*"
       },
       {
         "Effect": "Allow",
         "Action": ["s3:ListBucket"],
         "Resource": "arn:aws:s3:::purse-time-media",
         "Condition": {
           "StringLike": { "s3:prefix": ["uploads/*"] }
         }
       }
     ]
   }
   ```
5. **Configure `.env` and verify:**
   ```env
   STORAGE_BACKEND=s3
   AWS_STORAGE_BUCKET_NAME=purse-time-media
   AWS_S3_REGION_NAME=us-east-1
   AWS_ACCESS_KEY_ID=<key>
   AWS_SECRET_ACCESS_KEY=<secret>
   AWS_S3_CUSTOM_DOMAIN=media.yourdomain.com
   ```
   ```powershell
   python manage.py check_storage --verify-http
   ```

## Key Endpoints
- Health: `GET http://127.0.0.1:8000/api/health`
- Swagger Docs: `http://127.0.0.1:8000/api/docs/`
- GraphQL / GraphiQL: `http://127.0.0.1:8000/graphql`
- Auth: `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/auth/me`
- Media Uploads: `POST /api/media/upload` (multipart), `POST /api/media/presign` + `POST /api/media/complete` (direct-to-S3 for large videos/assets)

## Production Deployment

This repo is ready to deploy on **Render** (`render.yaml`), **Railway / Heroku / Fly.io** (`Procfile` or `Dockerfile`), or **AWS ECS / App Runner** (`Dockerfile`):

- **WSGI Server:** Gunicorn configured via [gunicorn.conf.py](gunicorn.conf.py) (`WEB_CONCURRENCY`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT`).
- **Static Files:** WhiteNoise (`CompressedManifestStaticFilesStorage`) serves Django Admin and Swagger static assets directly with no extra Nginx/S3 static setup.
- **Security Hardening (`DJANGO_DEBUG=false`):** Enforces a non-default `DJANGO_SECRET_KEY`, `SECURE_SSL_REDIRECT` (with `/api/health` exempted for load balancers), HSTS (`31536000`), secure cookies, `X-Frame-Options: DENY`, and `CSRF_TRUSTED_ORIGINS`.
- **Health Check:** `GET /api/health` verifies PostgreSQL connectivity (`SELECT 1`), returning `200` or `503`.

### Required Production Environment Variables
```env
DJANGO_DEBUG=false
DJANGO_SECRET_KEY=<generate-a-64-char-random-secret>
DJANGO_ALLOWED_HOSTS=api.yourdomain.com
PUBLIC_API_BASE_URL=https://api.yourdomain.com
CORS_ALLOWED_ORIGINS=https://yourdomain.com,https://your-site.pages.dev
CORS_ALLOWED_ORIGIN_REGEXES=^https://.*\.pages\.dev$
DATABASE_URL=postgresql://...
DATABASE_SSL_REQUIRE=true
STORAGE_BACKEND=s3
AWS_STORAGE_BUCKET_NAME=arn:aws:s3:ap-northeast-1:<account>:accesspoint/<ap-name>
AWS_S3_REGION_NAME=ap-northeast-1
AWS_S3_CUSTOM_DOMAIN=<bucket>.s3.ap-northeast-1.amazonaws.com
AWS_ACCESS_KEY_ID=<key>
AWS_SECRET_ACCESS_KEY=<secret>
```

### Deploy Check
```powershell
python manage.py check --deploy
python manage.py collectstatic --noinput
python manage.py check_storage --verify-http
```

## Verification

```powershell
python manage.py check
python manage.py check_storage
python manage.py test
```
