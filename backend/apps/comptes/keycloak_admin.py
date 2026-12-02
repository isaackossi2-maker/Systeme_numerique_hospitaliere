"""
Client de l'API d'administration de Keycloak.

L'API Django gère les comptes (invitation du personnel, rôles, désactivation,
inscription des patients) en appelant Keycloak, qui reste la SOURCE DE VÉRITÉ
des identités. Elle s'authentifie avec un « compte de service » (flux OAuth2
client_credentials) qui n'a QUE les droits nécessaires : gérer les utilisateurs
du domaine saint-charles. Il ne peut pas modifier la configuration du domaine.

Le secret de ce compte de service est injecté par variable d'environnement
(.env en développement, Vault en production) : jamais dans le code.
"""
import logging
import time

import requests
from django.conf import settings

from apps.comptes.models import Role

journal = logging.getLogger(__name__)

# Rôles que l'API a le droit d'attribuer. Toute autre valeur est refusée, même si
# le compte de service aurait techniquement le droit de l'attribuer.
ROLES_ATTRIBUABLES = {r.value for r in Role}


class ErreurKeycloak(Exception):
    def __init__(self, message, statut=None):
        super().__init__(message)
        self.statut = statut


class ClientKeycloakAdmin:
    DELAI = 10  # secondes : on ne bloque jamais une requête indéfiniment

    def __init__(self):
        self.base = f"{settings.KEYCLOAK_ADMIN_URL.rstrip('/')}"
        self.realm = settings.KEYCLOAK_REALM
        self._jeton = None
        self._expire = 0.0

    # --- Authentification du compte de service ------------------------------------
    def _jeton_valide(self) -> str:
        if self._jeton and time.monotonic() < self._expire - 30:
            return self._jeton
        r = requests.post(
            f"{self.base}/realms/{self.realm}/protocol/openid-connect/token",
            data={"grant_type": "client_credentials", "client_id": settings.KEYCLOAK_ADMIN_CLIENT_ID,
                  "client_secret": settings.KEYCLOAK_ADMIN_CLIENT_SECRET},
            timeout=self.DELAI,
        )
        if r.status_code != 200:
            raise ErreurKeycloak("Authentification du compte de service Keycloak impossible.", r.status_code)
        donnees = r.json()
        self._jeton, self._expire = donnees["access_token"], time.monotonic() + donnees["expires_in"]
        return self._jeton

    def _appel(self, methode, chemin, **kwargs):
        url = f"{self.base}/admin/realms/{self.realm}{chemin}"
        r = requests.request(methode, url, headers={"Authorization": f"Bearer {self._jeton_valide()}"},
                             timeout=self.DELAI, **kwargs)
        if r.status_code == 409:
            raise ErreurKeycloak("Ce nom d'utilisateur ou ce courriel existe déjà.", 409)
        if r.status_code >= 400:
            journal.error("Keycloak %s %s -> %s", methode, chemin, r.status_code)
            raise ErreurKeycloak("Le service d'identité a refusé l'opération.", r.status_code)
        return r

    # --- Utilisateurs -------------------------------------------------------------------
    def creer_utilisateur(self, nom_utilisateur, courriel, prenom, nom) -> str:
        r = self._appel("POST", "/users", json={
            "username": nom_utilisateur, "email": courriel, "firstName": prenom, "lastName": nom,
            "enabled": True, "emailVerified": False,
        })
        return r.headers["Location"].rstrip("/").rsplit("/", 1)[-1]   # identifiant (« sub ») du nouveau compte

    def supprimer_utilisateur(self, keycloak_id):
        """Seulement pour défaire une invitation qui a échoué (le compte n'a jamais servi)."""
        try:
            self._appel("DELETE", f"/users/{keycloak_id}")
        except ErreurKeycloak:
            journal.error("Compte Keycloak orphelin à supprimer manuellement : %s", keycloak_id)

    def modifier_utilisateur(self, keycloak_id, **champs):
        correspondance = {"prenom": "firstName", "nom": "lastName", "courriel": "email", "actif": "enabled"}
        corps = {correspondance[k]: v for k, v in champs.items() if k in correspondance}
        if corps:
            self._appel("PUT", f"/users/{keycloak_id}", json=corps)

    def definir_actif(self, keycloak_id, actif: bool):
        """Désactiver dans KEYCLOAK : la personne ne peut plus se connecter du tout."""
        self.modifier_utilisateur(keycloak_id, actif=actif)
        if not actif:
            self._appel("POST", f"/users/{keycloak_id}/logout")   # ferme ses sessions ouvertes

    def roles(self, keycloak_id) -> set[str]:
        r = self._appel("GET", f"/users/{keycloak_id}/role-mappings/realm")
        return {role["name"] for role in r.json()} & ROLES_ATTRIBUABLES

    def definir_roles(self, keycloak_id, roles):
        """Remplace les rôles MÉTIER du compte (les rôles techniques de Keycloak ne sont pas touchés)."""
        roles = {str(getattr(r, "value", r)) for r in roles}
        if not roles <= ROLES_ATTRIBUABLES:
            raise ErreurKeycloak(f"Rôle inconnu : {roles - ROLES_ATTRIBUABLES}")
        actuels = self.roles(keycloak_id)
        tous = {role["name"]: role for role in self._appel("GET", "/roles").json()}
        if a_retirer := [tous[r] for r in actuels - roles]:
            self._appel("DELETE", f"/users/{keycloak_id}/role-mappings/realm", json=a_retirer)
        if a_ajouter := [tous[r] for r in roles - actuels]:
            self._appel("POST", f"/users/{keycloak_id}/role-mappings/realm", json=a_ajouter)

    def envoyer_invitation(self, keycloak_id, actions=("UPDATE_PASSWORD", "CONFIGURE_TOTP", "VERIFY_EMAIL")):
        """
        Courriel envoyé PAR KEYCLOAK avec un lien à durée limitée (72 h) : la personne
        choisit son mot de passe et configure sa 2FA. L'administrateur ne connaît
        jamais le mot de passe.
        """
        self._appel(
            "PUT", f"/users/{keycloak_id}/execute-actions-email",
            params={"lifespan": 72 * 3600, "client_id": settings.KEYCLOAK_CLIENT_WEB,
                    "redirect_uri": settings.URL_PORTAIL},
            json=list(actions),
        )

    def reinitialiser_2fa(self, keycloak_id) -> int:
        """Supprime les appareils TOTP (téléphone perdu) : une nouvelle configuration sera exigée."""
        credentiels = self._appel("GET", f"/users/{keycloak_id}/credentials").json()
        otp = [c for c in credentiels if c.get("type") == "otp"]
        for c in otp:
            self._appel("DELETE", f"/users/{keycloak_id}/credentials/{c['id']}")
        return len(otp)


_client = None


def client_admin() -> ClientKeycloakAdmin:
    global _client
    if _client is None:
        _client = ClientKeycloakAdmin()
    return _client
