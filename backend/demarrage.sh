#!/bin/sh
# Démarrage de l'API en DÉVELOPPEMENT (docker-compose) :
#   1. applique les migrations ;
#   2. charge les données FICTIVES et les comptes de démonstration ;
#   3. lance le serveur.
# En Kubernetes, les migrations s'exécutent dans un Job Helm séparé (hook
# pre-upgrade) et ce script n'est pas utilisé.
set -eu

python manage.py migrate --noinput

if [ "${CHARGER_DONNEES_DEMO:-false}" = "true" ]; then
    python manage.py charger_demo
fi

exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --worker-tmp-dir /tmp \
    --access-logfile - --forwarded-allow-ips "*"
