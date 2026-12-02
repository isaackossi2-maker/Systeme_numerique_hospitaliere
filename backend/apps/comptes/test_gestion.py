"""
Gestion des comptes par l'administrateur système (invitation, rôles, désactivation, 2FA).
Keycloak est remplacé par un double (mock) : on vérifie ce que l'API lui DEMANDE.
"""
from unittest import mock

import pytest

from apps.audit.models import EvenementAudit
from apps.comptes.keycloak_admin import ErreurKeycloak
from apps.comptes.models import Role, Utilisateur

ADMIN = Role.ADMIN_TI.value


@pytest.fixture
def kc():
    with mock.patch("apps.comptes.services.client_admin") as fabrique:
        client = fabrique.return_value
        client.creer_utilisateur.return_value = "11111111-2222-3333-4444-555555555555"
        client.reinitialiser_2fa.return_value = 1
        yield client


INVITATION = {"username": "inf.nouvelle", "email": "inf.nouvelle@saint-charles.example", "first_name": "Léa",
              "last_name": "Nouvelle", "roles": ["infirmier"]}


def test_inviter_un_membre_du_personnel(monde, client, kc):
    r = client(monde.u[ADMIN]).post("/api/comptes/", {**INVITATION, "service": monde.med.pk}, format="json")
    assert r.status_code == 201, r.data
    kc.creer_utilisateur.assert_called_once_with("inf.nouvelle", INVITATION["email"], "Léa", "Nouvelle")
    kc.definir_roles.assert_called_once_with("11111111-2222-3333-4444-555555555555", {"infirmier"})
    kc.envoyer_invitation.assert_called_once()                     # courriel : la personne choisit son mot de passe
    compte = Utilisateur.objects.get(username="inf.nouvelle")
    assert compte.roles == {"infirmier"} and compte.service == monde.med
    assert not compte.has_usable_password()                        # aucun mot de passe connu de l'admin
    assert EvenementAudit.objects.filter(action="creation", ressource_type="comptes.Utilisateur").exists()


def test_le_role_patient_ne_s_attribue_pas_par_invitation(monde, client, kc):
    r = client(monde.u[ADMIN]).post("/api/comptes/", {**INVITATION, "roles": ["patient"]}, format="json")
    assert r.status_code == 400
    kc.creer_utilisateur.assert_not_called()


def test_invitation_echouee_est_defaite_dans_keycloak(monde, client, kc):
    """Action compensatoire : si le courriel échoue, le compte Keycloak créé est supprimé."""
    kc.envoyer_invitation.side_effect = ErreurKeycloak("SMTP indisponible", 500)
    r = client(monde.u[ADMIN]).post("/api/comptes/", INVITATION, format="json")
    assert r.status_code == 502
    kc.supprimer_utilisateur.assert_called_once_with("11111111-2222-3333-4444-555555555555")
    assert not Utilisateur.objects.filter(username="inf.nouvelle").exists()


def test_doublon_dans_keycloak_renvoie_409(monde, client, kc):
    kc.creer_utilisateur.side_effect = ErreurKeycloak("Ce nom d'utilisateur ou ce courriel existe déjà.", 409)
    assert client(monde.u[ADMIN]).post("/api/comptes/", INVITATION, format="json").status_code == 409


def test_changer_les_roles_et_le_service(monde, client, kc):
    cible = monde.u["medecin_chir"]
    cible.keycloak_id = "99999999-2222-3333-4444-555555555555"
    cible.save()
    cible.refresh_from_db()   # keycloak_id redevient un UUID, comme dans la vue
    r = client(monde.u[ADMIN]).patch(f"/api/comptes/{cible.pk}/", {"roles": ["medecin", "direction"],
                                                                   "service": monde.med.pk}, format="json")
    assert r.status_code == 200 and r.data["roles"] == ["direction", "medecin"]
    kc.definir_roles.assert_called_once_with(cible.keycloak_id, {"medecin", "direction"})


def test_separation_des_taches_pas_de_modification_de_soi_meme(monde, client, kc):
    admin = monde.u[ADMIN]
    assert client(admin).patch(f"/api/comptes/{admin.pk}/", {"roles": ["direction", "admin_ti"]},
                               format="json").status_code == 400
    assert client(admin).post(f"/api/comptes/{admin.pk}/desactiver/").status_code == 400
    kc.definir_roles.assert_not_called()


def test_un_admin_peut_retirer_le_role_d_un_autre_s_il_en_reste_un(monde, client, kc):
    from apps.commun import fabriques as f

    second = f.utilisateur("admin2", [ADMIN])
    assert client(second).patch(f"/api/comptes/{monde.u[ADMIN].pk}/", {"roles": ["direction"]},
                                format="json").status_code == 200


def test_dernier_admin_refuse_au_niveau_du_service(monde, kc):
    from django.core.exceptions import ValidationError

    from apps.commun import fabriques as f
    from apps.comptes import services

    autre = f.utilisateur("autre_admin", [ADMIN])
    autre.is_active = False
    autre.save()
    with pytest.raises(ValidationError, match="dernier administrateur"):
        services.definir_actif(monde.u[Role.DIRECTION.value], monde.u[ADMIN], False)


def test_desactiver_bloque_aussi_dans_keycloak(monde, client, kc):
    cible = monde.u[Role.STOCKS.value]
    cible.keycloak_id = "88888888-2222-3333-4444-555555555555"
    cible.save()
    cible.refresh_from_db()   # keycloak_id redevient un UUID, comme dans la vue
    r = client(monde.u[ADMIN]).post(f"/api/comptes/{cible.pk}/desactiver/")
    assert r.status_code == 200 and r.data["is_active"] is False
    kc.definir_actif.assert_called_once_with(cible.keycloak_id, False)


def test_reinitialiser_2fa_et_renvoyer_invitation(monde, client, kc):
    cible = monde.u[Role.INFIRMIER.value]
    cible.keycloak_id = "77777777-2222-3333-4444-555555555555"
    cible.save()
    cible.refresh_from_db()   # keycloak_id redevient un UUID, comme dans la vue
    admin = client(monde.u[ADMIN])
    assert admin.post(f"/api/comptes/{cible.pk}/reinitialiser-2fa/").data["appareils_retires"] == 1
    assert admin.post(f"/api/comptes/{cible.pk}/renvoyer-invitation/").status_code == 200
    kc.envoyer_invitation.assert_called_once_with(cible.keycloak_id)


@pytest.mark.parametrize("role", [r.value for r in Role if r != Role.ADMIN_TI])
def test_seul_l_administrateur_systeme_gere_les_comptes(monde, client, kc, role):
    assert client(monde.u[role]).post("/api/comptes/", INVITATION, format="json").status_code == 403
