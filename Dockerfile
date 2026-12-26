FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

# Install runtime dependencies for Pillow and psycopg
RUN apt-get update && apt-get install -y --no-install-recommends \
    libjpeg62-turbo \
    zlib1g \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

RUN sed -i 's/\r$//' /app/docker/entrypoint.sh \
    && chmod +x /app/docker/entrypoint.sh \
    && DJANGO_DEBUG=false DJANGO_SECRET_KEY=build-only-collectstatic-placeholder \
       DATABASE_URL=sqlite:///:memory: \
       python manage.py collectstatic --noinput \
    && useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; hosts=[h.strip() for h in os.getenv('DJANGO_ALLOWED_HOSTS','localhost').split(',') if h.strip() and h.strip()!='*']; req=urllib.request.Request(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}/api/health', headers={'Host': hosts[0] if hosts else 'localhost', 'X-Forwarded-Proto': 'https'}); urllib.request.urlopen(req, timeout=3)" || exit 1

ENTRYPOINT ["/app/docker/entrypoint.sh"]
