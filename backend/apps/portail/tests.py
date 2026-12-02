"""Portail patient et Loi 25 (sections 3.6, 5.3, 10.3)."""
import json
from datetime import timedelta

from django.utils import timezone

from apps.commun import fabriques as f
from apps.comptes.models import Role
from apps.portail.models import ConsentementEvenement, DemandeDroit, Finalite, a_consenti

PAT, MED, ADM = Role.PATIENT.value, Role.MEDECIN.value, Role.ADMISSION.value


def test_consentements_par_defaut_non_accordes_puis_retrait(monde, client):
    """Confidentialité par défaut + retrait d'un consentement (section 10.3)."""
    portail = client(monde.u[PAT])
    etat = {e["finalite"]: e["accorde"] for e in portail.get("/api/portail/consentements/").data["etat"]}
    assert set(etat.values()) == {False}

    portail.post("/api/portail/consentements/", {"finalite": "rappels_courriel", "accorde": True}, format="json")
    assert a_consenti(monde.patient, Finalite.RAPPELS_COURRIEL)
    portail.post("/api/portail/consentements/", {"finalite": "rappels_courriel", "accorde": False}, format="json")
    assert not a_consenti(monde.patient, Finalite.RAPPELS_COURRIEL)

    historique = portail.get("/api/portail/consentements/").data["historique"]
    assert [h["accorde"] for h in historique] == [False, True]       # tout est daté et conservé


def test_retrait_du_consentement_arrete_les_rappels(monde):
    from django.core import mail

    from apps.rendezvous.models import RendezVous
    from apps.rendezvous.taches import envoyer_rappels

    RendezVous.objects.filter(pk=monde.rdv.pk).update(debut=timezone.now() + timedelta(hours=3),
                                                      fin=timezone.now() + timedelta(hours=3, minutes=30))
    ConsentementEvenement.objects.create(patient=monde.patient, cree_par=monde.u[PAT], finalite="rappels_courriel",
                                         accorde=False, mode="portail")
    assert envoyer_rappels() == 0 and len(mail.outbox) == 0


def test_un_patient_ne_voit_jamais_les_donnees_d_un_autre(monde, client):
    """OWASP A01 (IDOR) : aucun paramètre ne permet de viser un autre patient."""
    intrus_compte = f.utilisateur("intrus", [PAT])
    intrus = f.patient(monde.u[ADM], "Intrus")
    intrus.compte = intrus_compte
    intrus.save()
    c = client(intrus_compte)
    assert c.get("/api/portail/rendezvous/").data["results"] == []
    assert c.post(f"/api/portail/rendezvous/{monde.rdv.pk}/annuler/").status_code == 404
    assert c.get(f"/api/portail/resultats/?patient={monde.patient.pk}").data["results"] == []
    assert c.get(f"/api/patients/{monde.patient.pk}/").status_code == 403


def test_demande_d_acces_avec_delai_de_30_jours(monde, client):
    portail = client(monde.u[PAT])
    r = portail.post("/api/portail/demandes/", {"type": "acces", "description": "Copie de mon dossier"},
                     format="json")
    assert r.status_code == 201 and 29 <= r.data["jours_restants"] <= 30
    assert portail.post("/api/portail/demandes/", {"type": "rectification"}, format="json").status_code == 400

    rprp = client(monde.u[Role.RPRP.value])
    demande_id = rprp.get("/api/conformite/demandes/?ouvertes=1").data["results"][0]["id"]
    r = rprp.patch(f"/api/conformite/demandes/{demande_id}/", {"statut": "refusee"}, format="json")
    assert r.status_code == 400                                      # un refus doit être motivé
    r = rprp.patch(f"/api/conformite/demandes/{demande_id}/", {"statut": "completee", "reponse": "Envoyé."},
                   format="json")
    assert r.status_code == 200 and r.data["traitee_le"] is not None


def test_demande_en_retard(monde):
    d = DemandeDroit.objects.create(patient=monde.patient, cree_par=monde.u[PAT], type="acces")
    DemandeDroit.objects.filter(pk=d.pk).update(echeance=timezone.now() - timedelta(days=1))
    d.refresh_from_db()
    assert d.en_retard


def test_export_portabilite_json(monde, client):
    r = client(monde.u[PAT]).get("/api/portail/export/")
    donnees = json.loads(r.content)
    assert r["Content-Type"].startswith("application/json")
    assert donnees["identite"]["nam"] == monde.patient.nam
    assert donnees["resultats"] == []                                # rien de non publié
    assert DemandeDroit.objects.filter(type="portabilite", statut="completee").exists()


def test_liste_des_acces_a_mon_dossier(monde, client):
    client(monde.u[MED]).get(f"/api/patients/{monde.patient.pk}/notes/")
    acces = client(monde.u[PAT]).get("/api/portail/acces/").data
    assert any(a["personne"] == "Medecin Test" and a["action"] == "Consultation" for a in acces)


def test_saisie_papier_par_l_admission(monde, client):
    r = client(monde.u[ADM]).post(f"/api/patients/{monde.patient.pk}/consentements/",
                                  {"finalite": "teleconsultation", "accorde": True}, format="json")
    assert r.status_code == 201 and r.data["mode"] == "papier"


def test_consentement_ne_se_modifie_pas(monde):
    import pytest

    evt = ConsentementEvenement.objects.create(patient=monde.patient, cree_par=monde.u[PAT], finalite="recherche",
                                               accorde=True, mode="portail")
    evt.accorde = False
    with pytest.raises(ValueError):
        evt.save()
