"""Chiffrement applicatif, index aveugle, sondes et en-têtes (sections 5.1, 5.5, 9.1)."""
import base64
import os

import pytest
from cryptography.exceptions import InvalidTag
from django.test import override_settings

from apps.commun import chiffrement
from apps.commun.chiffrement import chiffrer, dechiffrer, empreinte


def cle():
    return base64.b64encode(os.urandom(32)).decode()


@pytest.fixture(autouse=True)
def vider_cache_cles():
    chiffrement._cles.cache_clear()
    yield
    chiffrement._cles.cache_clear()


def test_aller_retour_et_nonce_aleatoire():
    a, b = chiffrer("TREM80010112"), chiffrer("TREM80010112")
    assert a != b                                   # même texte, chiffrés différents (nonce)
    assert dechiffrer(a) == dechiffrer(b) == "TREM80010112"


def test_falsification_detectee():
    version, nonce, texte = chiffrer("secret").split(":")
    octets = bytearray(base64.b64decode(texte))
    octets[0] ^= 1                                  # on modifie UN bit
    with pytest.raises(InvalidTag):
        dechiffrer(f"{version}:{nonce}:{base64.b64encode(bytes(octets)).decode()}")


def test_rotation_des_cles(settings):
    ancienne = chiffrer("valeur chiffrée avec v1")
    nouvelle_cle = cle()
    with override_settings(CHIFFREMENT_CLES=f"{settings.CHIFFREMENT_CLES},v2:{nouvelle_cle}",
                           CHIFFREMENT_CLE_ACTIVE="v2"):
        chiffrement._cles.cache_clear()
        assert chiffrer("x").startswith("v2:")       # les nouvelles écritures utilisent v2
        assert dechiffrer(ancienne) == "valeur chiffrée avec v1"   # les anciennes restent lisibles


def test_empreinte_deterministe_normalisee_et_dependante_de_la_cle():
    avec_notre_cle = empreinte("TREM80010112")
    assert empreinte("trem 8001 0112") == avec_notre_cle          # espaces et casse ignorés
    with override_settings(EMPREINTE_CLE=cle()):
        # Sans NOTRE clé, impossible de recalculer l'empreinte : un attaquant qui
        # hache tous les NAM possibles n'obtient pas les mêmes valeurs.
        assert empreinte("TREM80010112") != avec_notre_cle


def test_lien_de_soins_jamais_pour_un_role_non_clinique(monde):
    """Défense en profondeur : même si la matrice laissait passer, le lien de soins refuse."""
    from apps.commun.lien_soins import raison_acces
    from apps.comptes.models import Role

    for role in (Role.ADMIN_TI, Role.ADMISSION, Role.DIRECTION, Role.STOCKS, Role.RPRP, Role.PATIENT):
        assert raison_acces(monde.u[role.value], monde.patient) is None
    assert raison_acces(monde.u[Role.MEDECIN.value], monde.patient) == "service"


def test_sondes(client, db):
    assert client(None).get("/health").json() == {"statut": "ok"}
    assert client(None).get("/ready").status_code == 200


def test_entetes_de_securite(client, db):
    r = client(None).get("/health")
    assert r["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in r["Content-Security-Policy"]
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["Cache-Control"] == "no-store"


def test_documentation_openapi(client, db):
    r = client(None).get("/api/schema/")
    assert r.status_code == 200 and b"openapi: 3" in r.content
