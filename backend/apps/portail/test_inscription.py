"""Inscription des patients au portail (code d'activation ou nouveau dossier)."""
import uuid
from datetime import timedelta
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.commun import fabriques as f
from apps.comptes.models import Role
from apps.patients.models import CodeActivation, Patient


@pytest.fixture
def kc():
    with mock.patch("apps.portail.inscription.client_admin") as fabrique:
        yield fabrique.return_value


@pytest.fixture
def nouveau_compte(db):
    """Compte créé sur la page d'inscription Keycloak : AUCUN rôle."""
    cache.clear()   # remet à zéro la limitation des essais
    u = f.utilisateur("nouvelle.personne")
    u.keycloak_id = uuid.uuid4()
    u.email = "nouvelle@exemple.test"
    u.save()
    return u


def code_pour(monde, patient):
    return CodeActivation.generer(monde.u[Role.ADMISSION.value], patient)[1]


def test_compte_sans_role_n_a_acces_a_rien_sauf_l_inscription(monde, client, nouveau_compte):
    c = client(nouveau_compte)
    assert c.get("/api/moi/").data["inscription_a_finaliser"] is True
    assert c.get("/api/portail/resultats/").status_code == 403
    assert c.get(f"/api/patients/{monde.patient.pk}/").status_code == 403


def test_activation_avec_code(monde, client, nouveau_compte, kc):
    code = code_pour(monde, monde.autre_patient)
    r = client(nouveau_compte).post("/api/inscription/activer/", {"code": code.lower(), "date_naissance": "1980-01-01"},
                                    format="json")
    assert r.status_code == 200, r.data
    monde.autre_patient.refresh_from_db()
    assert monde.autre_patient.compte == nouveau_compte
    kc.definir_roles.assert_called_once_with(nouveau_compte.keycloak_id, [Role.PATIENT])
    assert nouveau_compte.roles == {"patient"}
    # Le code est à usage unique.
    autre = f.utilisateur("autre.personne")
    autre.keycloak_id = uuid.uuid4()
    autre.save()
    assert client(autre).post("/api/inscription/activer/", {"code": code, "date_naissance": "1980-01-01"},
                              format="json").status_code == 400


def test_code_et_date_de_naissance_requis_ensemble(monde, client, nouveau_compte, kc):
    code = code_pour(monde, monde.autre_patient)
    r = client(nouveau_compte).post("/api/inscription/activer/", {"code": code, "date_naissance": "1990-05-05"},
                                    format="json")
    assert r.status_code == 400 and "Code invalide" in str(r.data)       # message neutre
    kc.definir_roles.assert_not_called()


def test_tentative_refusee_reste_au_journal(monde, client, nouveau_compte, kc):
    from apps.audit.models import EvenementAudit

    client(nouveau_compte).post("/api/inscription/activer/", {"code": "ZZZZ-ZZZZ", "date_naissance": "1980-01-01"},
                                format="json")
    assert EvenementAudit.objects.filter(utilisateur=nouveau_compte, action="acces_refuse",
                                         details__motif="code_invalide").exists()


def test_code_expire_refuse(monde, client, nouveau_compte, kc):
    code = code_pour(monde, monde.autre_patient)
    CodeActivation.objects.update(expire_le=timezone.now() - timedelta(minutes=1))
    assert client(nouveau_compte).post("/api/inscription/activer/", {"code": code, "date_naissance": "1980-01-01"},
                                       format="json").status_code == 400


def test_nouveau_code_annule_le_precedent(monde):
    ancien = code_pour(monde, monde.autre_patient)
    code_pour(monde, monde.autre_patient)
    assert CodeActivation.trouver_valide(ancien) is None


def test_le_code_n_est_jamais_stocke_en_clair(monde):
    code = code_pour(monde, monde.autre_patient)
    objet = CodeActivation.objects.get()
    assert CodeActivation.normaliser(code) not in objet.code_empreinte


def test_essais_limites(monde, client, nouveau_compte, kc):
    c = client(nouveau_compte)
    statuts = [c.post("/api/inscription/activer/", {"code": "AAAA-AAAA", "date_naissance": "1980-01-01"},
                      format="json").status_code for _ in range(6)]
    assert statuts[:5] == [400] * 5 and statuts[5] == 429            # 6e essai dans l'heure : bloqué


def test_nouveau_dossier(monde, client, nouveau_compte, kc):
    r = client(nouveau_compte).post("/api/inscription/nouveau-dossier/", {
        "nom": "Nouvelle", "prenom": "Personne", "date_naissance": "1995-06-01", "sexe": "F",
        "nam": "NOUP95560199", "telephone": "819-555-0199"}, format="json")
    assert r.status_code == 201, r.data
    p = Patient.objects.get(compte=nouveau_compte)
    assert p.courriel == "nouvelle@exemple.test" and p.nam == "NOUP95560199"
    kc.definir_roles.assert_called_once()


def test_nam_deja_connu_exige_un_code(monde, client, nouveau_compte, kc):
    """Sinon, connaître le NAM d'un autre suffirait pour s'approprier son dossier."""
    r = client(nouveau_compte).post("/api/inscription/nouveau-dossier/", {
        "nom": "Tremblay", "prenom": "Test", "date_naissance": "1980-01-01", "sexe": "X",
        "nam": monde.patient.nam}, format="json")
    assert r.status_code == 400 and r.data["code"] == "dossier_existant"
    monde.patient.refresh_from_db()
    assert monde.patient.compte == monde.u[Role.PATIENT.value]       # inchangé
    kc.definir_roles.assert_not_called()


def test_le_personnel_ne_peut_pas_s_inscrire_comme_patient(monde, client, kc):
    medecin = monde.u[Role.MEDECIN.value]
    medecin.keycloak_id = uuid.uuid4()
    medecin.save()
    code = code_pour(monde, monde.autre_patient)
    assert client(medecin).post("/api/inscription/activer/", {"code": code, "date_naissance": "1980-01-01"},
                                format="json").status_code == 403


def test_un_patient_deja_relie_ne_peut_pas_prendre_un_second_dossier(monde, client, kc):
    patient = monde.u[Role.PATIENT.value]
    patient.keycloak_id = uuid.uuid4()
    patient.save()
    code = code_pour(monde, monde.autre_patient)
    assert client(patient).post("/api/inscription/activer/", {"code": code, "date_naissance": "1980-01-01"},
                                format="json").status_code == 403


def test_echec_keycloak_annule_la_liaison(monde, client, nouveau_compte, kc):
    from apps.comptes.keycloak_admin import ErreurKeycloak

    kc.definir_roles.side_effect = ErreurKeycloak("indisponible", 503)
    code = code_pour(monde, monde.autre_patient)
    r = client(nouveau_compte).post("/api/inscription/activer/", {"code": code, "date_naissance": "1980-01-01"},
                                    format="json")
    assert r.status_code == 502
    monde.autre_patient.refresh_from_db()
    assert monde.autre_patient.compte is None                        # tout ou rien
    assert CodeActivation.trouver_valide(code) is not None           # le code reste utilisable


def test_admission_remet_un_code_affiche_une_seule_fois(monde, client):
    r = client(monde.u[Role.ADMISSION.value]).post(f"/api/patients/{monde.autre_patient.pk}/code-activation/")
    assert r.status_code == 201 and len(r.data["code"]) == 9           # « XXXX-XXXX »
    assert client(monde.u[Role.ADMISSION.value]).post(
        f"/api/patients/{monde.patient.pk}/code-activation/").status_code == 409   # déjà relié
