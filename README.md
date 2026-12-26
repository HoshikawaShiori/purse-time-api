# Purse TIME API

Django REST Framework backend for the Purse TIME CMS & handbag showroom (`purse-time-cms`).

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver
```

## Verify

- Health endpoint: `GET http://127.0.0.1:8000/api/health/`
- Run checks & tests:

```powershell
python manage.py check
python manage.py test
```
