"""Admissions, lien de soins et bris de verre (sections 3.2, 4, 5.2, 10.3)."""
import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.admissions import services
from apps.admissions.models import AffectationLit
from apps.audit.models import AccesUrgence, EvenementAudit
from apps.commun import fabriques as f
from apps.comptes.models import Role

ADM, MED, INF = Role.ADMISSION.value, Role.MEDECIN.value, Role.INFIRMIER.value


# --- Concurrence réelle : deux fils, deux connexions PostgreSQL -----------------------

@pytest.mark.django_db(transaction=True)
def test_deux_requetes_simultanees_ne_donnent_jamais_le_meme_lit():
    """
    Critère d'acceptation 3.2, testé « pour de vrai » : deux agents
    attribuent le même lit AU MÊME MOMENT. Exactement un doit réussir.
    """
    agent = f.utilisateur("agent", [ADM])
    lit = f.lit("301")
    admissions = [f.admission(agent, f.patient(agent, f"Patient{i}")) for i in range(2)]
    depart = threading.Barrier(2)       # les deux fils démarrent ensemble
    resultats = []

    def attribuer(admission):
        try:
            depart.wait()
            services.affecter_lit(agent, admission, lit.pk)
            resultats.append("ok")
        except Exception as exc:  # noqa: BLE001
            resultats.append(type(exc).__name__)
        finally:
            connection.close()          # chaque fil a sa propre connexion

    fils = [threading.Thread(target=attribuer, args=(a,)) for a in admissions]
    for t in fils:
        t.start()
    for t in fils:
        t.join()

    assert sorted(resultats) == ["ValidationError", "ok"]
    assert AffectationLit.objects.filter(lit=lit, fin__isnull=True).count() == 1


# --- Parcours admission -> transfert -> congé ----------------------------------------

def test_parcours_admission_transfert_conge(monde, client):
    agent = client(monde.u[ADM])
    nouveau = f.patient(monde.u[ADM], "Roy")
    lit_libre = f.lit("103", monde.med)

    r = agent.post("/api/admissions/", {"patient": str(nouveau.pk), "motif": "Chute", "lit": lit_libre.pk},
                   format="json")
    assert r.status_code == 201, r.data
    adm_id = r.data["id"]
    assert r.data["lit_actuel"]["id"] == lit_libre.pk

    autre_lit = f.lit("104", monde.med)
    r = agent.post(f"/api/admissions/{adm_id}/transferer/", {"lit": autre_lit.pk, "motif": "Isolement"},
                   format="json")
    assert r.status_code == 200 and r.data["lit_actuel"]["id"] == autre_lit.pk
    assert len(r.data["affectations"]) == 2          # l'historique des lits est conservé

    r = agent.post(f"/api/admissions/{adm_id}/conge/")
    assert r.status_code == 200 and r.data["date_conge"] is not None
    assert not AffectationLit.objects.filter(lit=autre_lit, fin__isnull=True).exists()   # lit libéré


def test_lit_occupe_renvoie_une_erreur_claire(monde, client):
    nouveau = f.patient(monde.u[ADM], "Roy")
    r = client(monde.u[ADM]).post("/api/admissions/", {"patient": str(nouveau.pk), "motif": "x",
                                                       "lit": monde.lit1.pk}, format="json")
    assert r.status_code == 400
    assert "occupé" in str(r.data)


def test_etat_des_lits(monde, client):
    lits = client(monde.u[INF]).get("/api/lits/").data
    occupe = next(lit for lit in lits if lit["id"] == monde.lit1.pk)
    assert occupe["occupe"] and occupe["patient"]["nom"] == "Tremblay"
    assert set(occupe["patient"]) == {"id", "nom", "prenom"}      # minimisation : rien de clinique


def test_doublon_de_patient_detecte(monde, client):
    agent = client(monde.u[ADM])
    donnees = {"nom": "Tremblay", "prenom": "Test", "date_naissance": "1980-01-01", "sexe": "X",
               "nam": "TREM80010199"}
    r = agent.post("/api/patients/", donnees, format="json")
    assert r.status_code == 409 and r.data["code"] == "doublon_possible"
    r = agent.post("/api/patients/", {**donnees, "confirmer_doublon": True}, format="json")
    assert r.status_code == 201
    r = agent.post("/api/patients/", {**donnees, "nom": "Autre", "confirmer_doublon": True}, format="json")
    assert r.status_code == 409 and "assurance maladie" in str(r.data)     # même NAM : refus net


# --- Lien de soins ---------------------------------------------------------------------

def test_medecin_d_un_autre_service_est_refuse_et_journalise(monde, client):
    r = client(monde.u["medecin_chir"]).get(f"/api/patients/{monde.patient.pk}/notes/")
    assert r.status_code == 403
    assert EvenementAudit.objects.filter(utilisateur=monde.u["medecin_chir"], action="acces_refuse",
                                         patient_id=monde.patient.pk).exists()


def test_assignation_donne_acces_hors_service(monde, client):
    services.assigner(monde.u[ADM], monde.admission, monde.u["medecin_chir"])
    assert client(monde.u["medecin_chir"]).get(f"/api/patients/{monde.patient.pk}/notes/").status_code == 200


def test_toute_consultation_du_dossier_est_journalisee(monde, client):
    client(monde.u[MED]).get(f"/api/patients/{monde.patient.pk}/notes/")
    evt = EvenementAudit.objects.get(utilisateur=monde.u[MED], action="consultation",
                                     ressource_type="dme.NoteClinique")
    assert evt.patient_id == monde.patient.pk and evt.details["raison"] == "service"


def test_mes_patients(monde, client):
    ids = [p["id"] for p in client(monde.u[MED]).get("/api/patients/?mes_patients=1").data["results"]]
    assert ids == [str(monde.patient.pk)]
    assert client(monde.u["medecin_chir"]).get("/api/patients/?mes_patients=1").data["results"] == []


def test_pas_de_liste_complete_sans_critere(monde, client):
    assert client(monde.u[ADM]).get("/api/patients/").data["results"] == []
    assert len(client(monde.u[ADM]).get("/api/patients/?q=trem").data["results"]) == 1


# --- Bris de verre -----------------------------------------------------------------------

def test_bris_de_verre_complet(monde, client):
    """Section 10.3 : justification obligatoire, accès limité dans le temps, tracé, révisé."""
    medecin = client(monde.u["medecin_chir"])
    url_dossier = f"/api/patients/{monde.patient.pk}/allergies/"
    assert medecin.get(url_dossier).status_code == 403

    r = medecin.post("/api/bris-de-verre/", {"patient": str(monde.patient.pk), "justification": "urgence"},
                     format="json")
    assert r.status_code == 400                      # justification trop courte

    r = medecin.post("/api/bris-de-verre/", {"patient": str(monde.patient.pk),
                                             "justification": "Arrêt cardiaque au 3e, patient inconnu de l'équipe."},
                     format="json")
    assert r.status_code == 201
    assert medecin.get(url_dossier).status_code == 200
    assert EvenementAudit.objects.filter(action="bris_de_verre", patient_id=monde.patient.pk).exists()
    assert EvenementAudit.objects.filter(action="consultation", details__raison="bris_de_verre").exists()

    # L'accès expire tout seul.
    il_y_a = timezone.now() - timedelta(hours=2)
    AccesUrgence.objects.update(debut=il_y_a, expire_le=il_y_a + timedelta(hours=1))
    assert medecin.get(url_dossier).status_code == 403

    # Révision hebdomadaire par le RPRP.
    rprp = client(monde.u[Role.RPRP.value])
    a_reviser = rprp.get("/api/bris-de-verre/?a_reviser=1").data["results"]
    assert len(a_reviser) == 1
    r = rprp.post(f"/api/bris-de-verre/{a_reviser[0]['id']}/reviser/", {"decision": "justifie"}, format="json")
    assert r.status_code == 200 and r.data["decision"] == "justifie"


def test_conge_par_un_medecin_exige_le_lien_de_soins(monde, client):
    r = client(monde.u["medecin_chir"]).post(f"/api/admissions/{monde.admission.pk}/conge/")
    assert r.status_code == 403
    assert client(monde.u[MED]).post(f"/api/admissions/{monde.admission.pk}/conge/").status_code == 200
