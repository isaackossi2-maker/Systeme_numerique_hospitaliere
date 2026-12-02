#!/usr/bin/env sh
# Génère un fichier .env avec des secrets aléatoires (développement local).
set -eu
racine="$(cd "$(dirname "$0")/.." && pwd)"
cible="$racine/.env"
[ -f "$cible" ] && { echo ".env existe déjà : rien n'est modifié."; exit 0; }

alea() { openssl rand -base64 "$1"; }
mdp() { openssl rand -hex 18; }

sed -e "s|^DB_PASSWORD=.*|DB_PASSWORD=$(mdp)|" \
    -e "s|^KEYCLOAK_ADMIN_PASSWORD=.*|KEYCLOAK_ADMIN_PASSWORD=$(mdp)|" \
    -e "s|^KEYCLOAK_ADMIN_CLIENT_SECRET=.*|KEYCLOAK_ADMIN_CLIENT_SECRET=$(mdp)|" \
    -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$(alea 48)|" \
    -e "s|^CHIFFREMENT_CLES=.*|CHIFFREMENT_CLES=v1:$(alea 32)|" \
    -e "s|^EMPREINTE_CLE=.*|EMPREINTE_CLE=$(alea 32)|" \
    "$racine/.env.example" > "$cible"
echo ".env créé avec des secrets aléatoires."
