# syntax=docker/dockerfile:1
# Image de l'API Django (et des workers Celery : même image, autre commande).
# Règles de la section 9.1 : multi-étapes, base officielle à version fixée,
# utilisateur non root, aucun secret dans l'image, sondes /health et /ready.

# --- Étape 1 : construction des dépendances -----------------------------------------
FROM python:3.12.16-slim-trixie AS construction
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /construction
COPY requirements.txt .
# Les paquets s'installent dans un environnement virtuel qu'on copiera seul.
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements.txt

# --- Étape 2 : image finale, minimale --------------------------------------------------
FROM python:3.12.16-slim-trixie AS execution
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings \
    HOME=/tmp

# Correctifs de sécurité Debian parus depuis la publication de l'image de base.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*

# Utilisateur sans privilèges (UID fixe : compatible avec runAsNonRoot de Kubernetes).
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --no-create-home app

COPY --from=construction /opt/venv /opt/venv
WORKDIR /app
COPY --chown=root:root . .
RUN chmod 0755 /app/demarrage.sh

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--worker-tmp-dir", "/tmp", \
     "--access-logfile", "-", "--forwarded-allow-ips", "*"]
