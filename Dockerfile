# syntax=docker/dockerfile:1

# --- assets: Tailwind CSS (Node only at build time) ---
FROM node:24-alpine AS assets
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
# Tailwind scans templates and Python files for class names.
COPY static ./static
COPY templates ./templates
COPY catalog ./catalog
COPY core ./core
COPY notifications ./notifications
RUN npm run build

# --- build: dependencies into a virtualenv (wheels only, no compilers) ---
FROM python:3.13-slim AS build

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# Dependencies first, so a code change does not reinstall them (layer cache).
COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

# --- runtime: the virtualenv, the code and the collected static files ---
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    STATIC_ROOT=/app/staticfiles \
    MEDIA_ROOT=/vol/media

# Fixed numeric UID/GID: Kubernetes `runAsNonRoot` can verify it without /etc/passwd.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY manage.py ./
COPY it_company_task_manager ./it_company_task_manager
COPY core ./core
COPY catalog ./catalog
COPY notifications ./notifications
COPY api ./api
COPY templates ./templates
COPY static ./static
COPY --from=assets /src/static/css/app.css ./static/css/app.css

# Static files are part of the image (WhiteNoise serves them); the key is
# only needed to import the settings.
# static/src is Tailwind input (already built into css/app.css), not a static file.
RUN rm -rf static/src \
    && DJANGO_SECRET_KEY=collectstatic-only python manage.py collectstatic --noinput -v0 \
    && mkdir -p /vol/media \
    && chown -R app:app /vol/media

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/', timeout=2)"]
# Worker heartbeat files in /dev/shm: the root filesystem can be read-only.
CMD ["gunicorn", "it_company_task_manager.wsgi:application", \
     "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "2", \
     "--worker-tmp-dir", "/dev/shm", "--no-control-socket", \
     "--access-logfile", "-", "--forwarded-allow-ips", "*", \
     "--access-logformat", "%({x-forwarded-for}i)s \"%(r)s\" %(s)s %(b)s %(M)sms"]
