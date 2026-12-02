"""
Authentification par jeton OIDC (section 3.1).

On fabrique une vraie paire de clés RSA : la clé privée joue le rôle de
Keycloak (elle signe), la clé publique est celle que l'API utilise pour
vérifier. On teste les attaques classiques : jeton expiré, mauvaise
audience, mauvais émetteur, signature d'une autre clé, algorithme « none ».
"""
import time
import uuid
from unittest import mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings

from apps.audit.models import EvenementAudit
from apps.comptes.models import Utilisateur

ISS, AUD = "https://auth.test/realms/saint-charles", "saint-charles-api"
CLE_KEYCLOAK = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CLE_PIRATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jeton(cle=CLE_KEYCLOAK, alg="RS256", **surcharges):
    claims = {"iss": ISS, "aud": AUD, "sub": str(uuid.uuid4()), "iat": int(time.time()),
              "exp": int(time.time()) + 300, "sid": str(uuid.uuid4()), "preferred_username": "dre.test",
              "given_name": "Dre", "family_name": "Test", "realm_access": {"roles": ["medecin", "offline_access"]}}
    claims.update(surcharges)
    return jwt.encode(claims, cle, algorithm=alg)


@pytest.fixture
def faux_keycloak(db):
    cle_publique = mock.Mock(key=CLE_KEYCLOAK.public_key())
    with override_settings(OIDC_ISSUER=ISS, OIDC_AUDIENCE=AUD), \
            mock.patch("apps.comptes.authentification.client_jwks") as client:
        client.return_value.get_signing_key_from_jwt.return_value = cle_publique
        yield


def appel(client, jwt_texte):
    return client(None).get("/api/moi/", HTTP_AUTHORIZATION=f"Bearer {jwt_texte}")


def test_jeton_valide_cree_le_compte_et_synchronise_les_roles(faux_keycloak, client):
    r = appel(client, jeton())
    assert r.status_code == 200
    assert r.data["roles"] == ["medecin"]                     # « offline_access » ignoré : pas un rôle métier
    assert "notes.ecrire" in r.data["permissions"]
    assert Utilisateur.objects.get(username="dre.test").has_usable_password() is False
    assert EvenementAudit.objects.filter(action="connexion").count() == 1


def test_les_roles_suivent_keycloak(faux_keycloak, client):
    sub = str(uuid.uuid4())
    appel(client, jeton(sub=sub))
    r = appel(client, jeton(sub=sub, realm_access={"roles": ["infirmier"]}))
    assert r.data["roles"] == ["infirmier"]


@pytest.mark.parametrize("cas", ["expire", "audience", "emetteur", "autre_cle", "aucune_signature"])
def test_jetons_invalides_refuses(faux_keycloak, client, cas):
    jetons = {
        "expire": lambda: jeton(exp=int(time.time()) - 60),
        "audience": lambda: jeton(aud="autre-application"),
        "emetteur": lambda: jeton(iss="https://pirate.test"),
        "autre_cle": lambda: jeton(cle=CLE_PIRATE),
        "aucune_signature": lambda: jeton(cle=None, alg="none"),
    }
    assert appel(client, jetons[cas]()).status_code == 401


def test_meme_nom_autre_identite_refuse_en_production(faux_keycloak, client, settings):
    """Prévention de la prise de contrôle de compte : un nouveau « sub » ne reprend pas un compte existant."""
    settings.DEBUG = False
    appel(client, jeton(sub=str(uuid.uuid4())))
    assert appel(client, jeton(sub=str(uuid.uuid4()))).status_code == 401
    assert Utilisateur.objects.filter(username="dre.test").count() == 1


def test_meme_nom_autre_identite_relie_en_developpement(faux_keycloak, client, settings):
    settings.DEBUG = True
    appel(client, jeton(sub=str(uuid.uuid4())))
    nouveau_sub = str(uuid.uuid4())
    assert appel(client, jeton(sub=nouveau_sub)).status_code == 200
    assert str(Utilisateur.objects.get(username="dre.test").keycloak_id) == nouveau_sub


def test_compte_desactive_refuse(faux_keycloak, client):
    sub = str(uuid.uuid4())
    appel(client, jeton(sub=sub))
    Utilisateur.objects.filter(keycloak_id=sub).update(is_active=False)
    assert appel(client, jeton(sub=sub)).status_code == 401


def test_script_de_donnees_fictives(db):
    """Le script de démonstration fonctionne, est idempotent, et crée un compte par rôle."""
    from django.core.management import call_command

    from apps.comptes.models import Role
    from apps.patients.models import Patient

    call_command("charger_demo", patients=45)
    call_command("charger_demo")                                     # 2e appel : ne fait rien
    assert Patient.objects.count() == 45
    for role in Role:
        assert Utilisateur.objects.filter(groups__name=role.value).exists(), role
    assert Patient.objects.get(compte__username="patient.tremblay").admissions.filter(
        date_conge__isnull=True).exists()


def test_desactivation_par_l_admin_ti(monde, client):
    from apps.comptes.models import Role

    r = client(monde.u[Role.ADMIN_TI.value]).post(f"/api/comptes/{monde.u['medecin_chir'].pk}/desactiver/")
    assert r.status_code == 200 and r.data["is_active"] is False


def test_liste_des_medecins_pour_la_prise_de_rendez_vous(monde, client):
    from apps.comptes.models import Role

    r = client(monde.u[Role.PATIENT.value]).get("/api/comptes/cliniciens/")
    assert {m["nom"] for m in r.data} == {"Medecin Test", "Medecin_chir Test"}
    assert set(r.data[0]) == {"id", "nom", "service"}          # rien d'autre sur les comptes
