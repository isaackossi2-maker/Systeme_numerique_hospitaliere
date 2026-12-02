"""
Chiffrement applicatif des champs sensibles (énoncé, section 5.1).

Pourquoi chiffrer dans l'application alors que le disque est déjà chiffré ?
Le chiffrement du disque protège contre le vol du disque. Il ne protège PAS
contre quelqu'un qui lit la base (sauvegarde volée, injection SQL, DBA trop
curieux) : pour PostgreSQL, les données sont en clair. Avec le chiffrement
applicatif, la base ne voit que du texte chiffré ; la clé est ailleurs
(variables d'environnement injectées depuis Vault).

Algorithme : AES-256-GCM (chiffrement authentifié). Le « tag » GCM détecte
toute modification du texte chiffré : on ne peut pas le trafiquer sans la clé.

Format stocké :  v1:<nonce base64>:<texte chiffré base64>
Le préfixe de version permet la ROTATION des clés : on ajoute une clé v2,
on la rend active, les nouvelles écritures utilisent v2, et les anciennes
valeurs v1 restent lisibles jusqu'à leur re-chiffrement.
"""
import base64
import hashlib
import hmac
import os
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models


@lru_cache(maxsize=1)
def _cles() -> dict[str, bytes]:
    cles = {}
    for paire in settings.CHIFFREMENT_CLES.split(","):
        version, _, cle_b64 = paire.strip().partition(":")
        cle = base64.b64decode(cle_b64)
        if len(cle) != 32:
            raise ImproperlyConfigured(f"La clé de chiffrement {version} doit faire 32 octets (AES-256).")
        cles[version] = cle
    if settings.CHIFFREMENT_CLE_ACTIVE not in cles:
        raise ImproperlyConfigured("CHIFFREMENT_CLE_ACTIVE ne correspond à aucune clé.")
    return cles


def chiffrer(texte: str) -> str:
    version = settings.CHIFFREMENT_CLE_ACTIVE
    nonce = os.urandom(12)  # JAMAIS réutiliser un nonce avec la même clé en GCM
    chiffre = AESGCM(_cles()[version]).encrypt(nonce, texte.encode("utf-8"), None)
    return f"{version}:{base64.b64encode(nonce).decode()}:{base64.b64encode(chiffre).decode()}"


def dechiffrer(valeur: str) -> str:
    version, nonce_b64, chiffre_b64 = valeur.split(":", 2)
    clair = AESGCM(_cles()[version]).decrypt(base64.b64decode(nonce_b64), base64.b64decode(chiffre_b64), None)
    return clair.decode("utf-8")


def empreinte(texte: str) -> str:
    """
    « Index aveugle » : HMAC-SHA256 avec une clé DISTINCTE de celle du
    chiffrement. Déterministe (même entrée => même empreinte), donc on peut
    chercher et imposer l'unicité ; irréversible sans la clé.
    Pourquoi HMAC et pas un simple SHA-256 ? Il n'existe que quelques
    millions de NAM possibles : un attaquant pourrait tous les hacher et
    retrouver chaque NAM. Sans la clé HMAC, c'est impossible.
    """
    cle = base64.b64decode(settings.EMPREINTE_CLE)
    normalise = "".join(texte.split()).upper()
    return hmac.new(cle, normalise.encode("utf-8"), hashlib.sha256).hexdigest()


class ChampChiffre(models.TextField):
    """
    Champ Django transparent : on lit et écrit du texte clair dans le code,
    la base ne contient que du texte chiffré.
    Limite à connaître : impossible de filtrer (WHERE) ou trier sur ce champ.
    """

    def from_db_value(self, value, expression, connection):
        if value is None or value == "":
            return value
        return dechiffrer(value)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "":
            return value
        return chiffrer(value)
