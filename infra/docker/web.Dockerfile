# syntax=docker/dockerfile:1
# Front-end React : construit avec Node, servi par NGINX non root (section 9.1).

# --- Étape 1 : construction ------------------------------------------------------------
FROM node:26.14.0-alpine3.24 AS construction
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# --- Étape 2 : service des fichiers statiques ----------------------------------------------
# Image NGINX officielle « unprivileged » : écoute sur 8080 et s'exécute sans root.
FROM nginxinc/nginx-unprivileged:1.31.7-alpine3.24 AS execution
# L'image de base date de sa dernière publication : on applique les correctifs de
# sécurité Alpine parus depuis (OpenSSL, curl, brotli...), puis on retire curl,
# inutile ici (la sonde utilise wget). Moins de logiciels = moins de failles.
USER root
RUN apk upgrade --no-cache && apk del --no-cache curl
# Retour explicite à l'utilisateur non root de NGINX (UID 101) : ne pas dépendre de l'image de base.
USER 101
ENV KEYCLOAK_URL=http://localhost:8080 \
    KEYCLOAK_REALM=saint-charles \
    KEYCLOAK_CLIENT=saint-charles-web \
    API_URL=http://api:8000 \
    NGINX_ENVSUBST_FILTER="^(KEYCLOAK_|API_URL)"
COPY --from=construction /app/dist /usr/share/nginx/html
# Le gabarit est transformé en conf.d/default.conf au démarrage (envsubst).
# « infra » est un contexte de construction supplémentaire (docker-compose : additional_contexts).
COPY --from=infra nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=infra entetes-securite.inc.template /etc/nginx/templates/entetes-securite.inc.template
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
