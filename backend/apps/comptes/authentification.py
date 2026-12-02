"""
Authentification par jeton Keycloak (OpenID Connect), section 3.1.

Le parcours :
  1. Le front-end redirige l'utilisateur vers Keycloak (mot de passe + 2FA).
  2. Keycloak renvoie un jeton d'accès JWT signé avec SA clé privée RSA.
  3. Le front-end envoie ce jeton à chaque appel :  Authorization: Bearer <jwt>
  4. L'API vérifie la SIGNATURE avec la clé PUBLIQUE de Keycloak (JWKS),
     puis l'émetteur (iss), l'audience (aud) et l'expiration (exp).

L'API ne voit jamais le mot de passe et ne garde aucune session en mémoire :
elle est « sans état » (section 8), ce qui permet d'ajouter des réplicas.
"""
import logging

import jwt
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from apps.comptes.models import Role, Utilisateur

journal = logging.getLogger(__name__)
_client_jwks = None


def client_jwks():
    # PyJWKClient met en cache les clés publiques et les recharge quand
    # Keycloak en publie une nouvelle (rotation des clés de signature).
    global _client_jwks
    if _client_jwks is None:
        _client_jwks = jwt.PyJWKClient(settings.OIDC_JWKS_URL, cache_keys=True, lifespan=3600)
    return _client_jwks


def decoder_jeton(jeton: str) -> dict:
    cle = client_jwks().get_signing_key_from_jwt(jeton)
    return jwt.decode(
        jeton,
        cle.key,
        algorithms=["RS256"],          # JAMAIS « none » ni HS256 : attaque classique de confusion d'algorithme
        audience=settings.OIDC_AUDIENCE,
        issuer=settings.OIDC_ISSUER,
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        leeway=10,
    )


ROLES_CONNUS = {r.value for r in Role}


@transaction.atomic
def utilisateur_depuis_claims(claims: dict) -> Utilisateur:
    """Crée ou met à jour le compte local à partir du jeton (provisionnement « juste à temps »)."""
    sub = claims["sub"]
    nom_utilisateur = claims.get("preferred_username", sub)
    utilisateur = Utilisateur.objects.filter(keycloak_id=sub).first()
    if utilisateur is None:
        existant = Utilisateur.objects.filter(username=nom_utilisateur).first()
        if existant is not None and existant.keycloak_id is not None:
            # Même nom d'utilisateur, mais AUTRE identité Keycloak (« sub »). En production,
            # relier automatiquement serait une prise de contrôle de compte : un compte
            # Keycloak recréé avec le même nom hériterait des accès (et du dossier) d'un autre.
            if not settings.DEBUG:
                journal.error("Conflit d'identité pour %s : sub différent, liaison refusée.", nom_utilisateur)
                raise AuthenticationFailed("Conflit d'identité : contactez le soutien informatique.")
            # Développement : le domaine Keycloak est réimporté souvent (nouveaux « sub »).
            journal.warning("DEV : compte %s relié à une nouvelle identité Keycloak.", nom_utilisateur)
        # Premier passage : on relie un compte préparé par le script de données, sinon on en crée un.
        utilisateur = existant
        if utilisateur is None:
            utilisateur = Utilisateur(username=nom_utilisateur)
            utilisateur.set_unusable_password()   # le mot de passe vit dans Keycloak, pas ici
        utilisateur.keycloak_id = sub
    utilisateur.first_name = claims.get("given_name", "")
    utilisateur.last_name = claims.get("family_name", "")
    utilisateur.email = claims.get("email", "")
    utilisateur.save()

    # Keycloak est la source de vérité des rôles : on les synchronise.
    roles = set(claims.get("realm_access", {}).get("roles", [])) & ROLES_CONNUS
    if roles != utilisateur.roles:
        utilisateur.definir_roles(roles)
    return utilisateur


class AuthentificationKeycloak(BaseAuthentication):
    www_authenticate_realm = "api"

    def authenticate(self, request):
        entete = get_authorization_header(request).split()
        if not entete or entete[0].lower() != b"bearer":
            return None
        if len(entete) != 2:
            raise AuthenticationFailed("En-tête Authorization invalide.")
        try:
            claims = decoder_jeton(entete[1].decode())
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationFailed("Jeton expiré.") from exc
        except jwt.PyJWTError as exc:
            journal.warning("Jeton refusé : %s", exc)
            raise AuthenticationFailed("Jeton invalide.") from exc

        utilisateur = utilisateur_depuis_claims(claims)
        if not utilisateur.is_active:
            raise AuthenticationFailed("Compte désactivé.")
        self._journaliser_connexion(request, utilisateur, claims)
        return utilisateur, claims

    def authenticate_header(self, request):
        return f'Bearer realm="{self.www_authenticate_realm}"'

    @staticmethod
    def _journaliser_connexion(request, utilisateur, claims):
        """Une entrée CONNEXION par session Keycloak (claim « sid »), pas à chaque requête."""
        sid = claims.get("sid") or claims.get("jti")
        if sid and cache.add(f"session-vue:{sid}", 1, timeout=12 * 3600):
            from apps.audit.models import EvenementAudit
            from apps.commun.journal import _ip

            EvenementAudit.objects.create(
                utilisateur=utilisateur, roles=sorted(utilisateur.roles), action=EvenementAudit.Action.CONNEXION,
                ressource_type="session", adresse_ip=_ip(request),
            )
            # La connexion passe par Keycloak, pas par Django : on note nous-mêmes la dernière connexion
            # (utile à l'administrateur pour repérer les comptes inutilisés à désactiver).
            from django.utils import timezone

            Utilisateur.objects.filter(pk=utilisateur.pk).update(last_login=timezone.now())
