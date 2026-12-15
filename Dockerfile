# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# static/css/tailwind.css is committed: no Node nor Tailwind binary needed here.
# Dummy values: collectstatic only needs settings to load, not real secrets.
RUN SECRET_KEY=build-only ALLOWED_HOSTS=localhost DATABASE_URL=sqlite:////tmp/build.db \
    python manage.py collectstatic --noinput

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/private_media \
    && chown -R app:app /app/private_media
USER app

EXPOSE 8000
# PORT is provided by Render (and most PaaS); 8000 otherwise (docker compose).
# ensure_admin creates the first administrator from ADMIN_EMAIL/ADMIN_PASSWORD, once.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py createcachetable && python manage.py ensure_admin && exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${GUNICORN_WORKERS:-3} --access-logfile -"]
