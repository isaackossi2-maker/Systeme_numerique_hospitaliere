#!/usr/bin/env sh
# Vérification de bout en bout de l'API avec de VRAIS jetons Keycloak (développement).
# Utilise le client « outils-dev » (flux mot de passe, DEV SEULEMENT).
# Usage : ./scripts/verifier-api.sh      (la plateforme doit tourner : docker compose up)
set -u
KC=${KC:-http://127.0.0.1:8080/realms/saint-charles/protocol/openid-connect/token}
API=${API:-http://127.0.0.1:8000/api}
PY=${PY:-python3}

champ() { "$PY" -c "import sys,json; d=json.load(sys.stdin); print($1)"; }
SECRETS_TOTP="$(dirname "$0")/../e2e/.secrets-totp.json"
# Code TOTP (RFC 6238) si le compte a configuré sa 2FA (clés mémorisées par les tests e2e).
totp() {
  [ -f "$SECRETS_TOTP" ] || return 0
  "$PY" - "$SECRETS_TOTP" "$1" <<'EOF'
import base64, hashlib, hmac, json, struct, sys, time
secret = json.load(open(sys.argv[1])).get(sys.argv[2])
if secret:
    cle = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    h = hmac.new(cle, struct.pack(">Q", int(time.time()) // 30), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    print(f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}")
EOF
}
jeton() {
  code=$(totp "$1")
  curl -s -X POST "$KC" -d grant_type=password -d client_id=outils-dev -d username="$1" \
       -d 'password=Demo-Hopital-2026!' ${code:+-d totp="$code"} | champ "d.get('access_token','')"
}
statut() { curl -s -o /dev/null -w "%{http_code}" "$@"; }
verifier() {  # libellé, attendu, obtenu
  if [ "$2" = "$3" ]; then echo "  OK    $1 ($3)"; else echo "  ÉCHEC $1 : attendu $2, obtenu $3"; ECHECS=$((ECHECS+1)); fi
}
ECHECS=0

A=$(jeton admission); D=$(jeton direction); M=$(jeton dr.martin); L=$(jeton dre.lefebvre); P=$(jeton patient.tremblay)
[ -n "$A" ] || { echo "Impossible d'obtenir un jeton : Keycloak est-il démarré ?"; exit 1; }

PATIENT=$(curl -s "$API/patients/?q=tremblay" -H "Authorization: Bearer $A" | champ "d['results'][0]['id']")
echo "Patiente de démonstration : $PATIENT"
# Un AUTRE patient de médecine interne : Marie Tremblay a peut-être un bris de verre
# actif de dre.lefebvre (les tests e2e en déclenchent un, valable 60 minutes).
AUTRE=$(curl -s "$API/patients/?mes_patients=1" -H "Authorization: Bearer $M" \
        | champ "[p['id'] for p in d['results'] if p['id'] != '$PATIENT'][0]")

verifier "admission lit l'état des lits"            200 "$(statut "$API/lits/" -H "Authorization: Bearer $A")"
verifier "direction refusée sur les notes"          403 "$(statut "$API/patients/$PATIENT/notes/" -H "Authorization: Bearer $D")"
verifier "dr.martin (même service) lit les notes"   200 "$(statut "$API/patients/$PATIENT/notes/" -H "Authorization: Bearer $M")"
verifier "dre.lefebvre (autre service) refusée"     403 "$(statut "$API/patients/$AUTRE/notes/" -H "Authorization: Bearer $L")"
verifier "jeton trafiqué refusé"                    401 "$(statut "$API/moi/" -H "Authorization: Bearer ${A}x")"
verifier "sans jeton refusé"                        401 "$(statut "$API/moi/")"
verifier "direction lit le tableau de bord"         200 "$(statut "$API/tableau/" -H "Authorization: Bearer $D")"
verifier "patiente lit ses résultats publiés"       200 "$(statut "$API/portail/resultats/" -H "Authorization: Bearer $P")"
verifier "patiente refusée sur l'API clinique"      403 "$(statut "$API/patients/$PATIENT/" -H "Authorization: Bearer $P")"

echo
[ "$ECHECS" -eq 0 ] && echo "Toutes les vérifications réussissent." || { echo "$ECHECS échec(s)."; exit 1; }
