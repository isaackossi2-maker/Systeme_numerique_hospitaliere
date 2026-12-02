"""Rendez-vous et télémédecine (section 3.4)."""
from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.comptes.models import Role
from apps.rendezvous.models import RendezVous
from apps.rendezvous.taches import texte_rappel

PAT, MED, ADM = Role.PATIENT.value, Role.MEDECIN.value, Role.ADMISSION.value


def test_la_base_refuse_deux_rendez_vous_qui_se_chevauchent(monde):
    with pytest.raises(IntegrityError), transaction.atomic():
        RendezVous.objects.create(cree_par=monde.agent, patient=monde.autre_patient, medecin=monde.medecin,
                                  debut=monde.rdv.debut + timedelta(minutes=15),
                                  fin=monde.rdv.fin + timedelta(minutes=15))


def test_un_rendez_vous_annule_libere_le_creneau(monde):
    monde.rdv.statut = "annule"
    monde.rdv.save()
    RendezVous.objects.create(cree_par=monde.agent, patient=monde.autre_patient, medecin=monde.medecin,
                              debut=monde.rdv.debut, fin=monde.rdv.fin)


def test_prise_de_rendez_vous_depuis_le_portail(monde, client):
    portail = client(monde.u[PAT])
    jour = monde.rdv.debut.date().isoformat()
    creneaux = portail.get(f"/api/creneaux/?medecin={monde.medecin.pk}&date={jour}").data
    assert monde.rdv.debut not in [c["debut"] for c in creneaux]           # le créneau pris n'est pas proposé
    choix = creneaux[0]
    r = portail.post("/api/portail/rendezvous/", {"medecin": monde.medecin.pk, "debut": choix["debut"],
                                                  "fin": choix["fin"], "type": "virtuel"}, format="json")
    assert r.status_code == 201 and r.data["teleconsultation"].startswith("/teleconsultation/")

    # Le même créneau une seconde fois : 409 avec un message clair.
    r2 = portail.post("/api/portail/rendezvous/", {"medecin": monde.medecin.pk, "debut": choix["debut"],
                                                   "fin": choix["fin"]}, format="json")
    assert r2.status_code == 409 and "créneau" in r2.data["detail"]

    assert portail.post(f"/api/portail/rendezvous/{r.data['id']}/annuler/").data["statut"] == "annule"


def test_hors_disponibilites_refuse(monde, client):
    debut = monde.rdv.debut + timedelta(hours=10)
    r = client(monde.u[PAT]).post("/api/portail/rendezvous/", {
        "medecin": monde.medecin.pk, "debut": debut.isoformat(), "fin": (debut + timedelta(minutes=30)).isoformat()},
        format="json")
    assert r.status_code == 400


def test_lien_de_teleconsultation_unique_et_limite_dans_le_temps(monde, client):
    jeton = monde.rdv.jeton_teleconsultation
    assert len(jeton) >= 40
    url = f"/api/teleconsultation/{jeton}/"

    assert client(monde.u[PAT]).get(url).data["valide"] is False            # demain : trop tôt
    RendezVous.objects.filter(pk=monde.rdv.pk).update(debut=timezone.now() + timedelta(minutes=10),
                                                      fin=timezone.now() + timedelta(minutes=40))
    r = client(monde.u[PAT]).get(url)
    assert r.data["valide"] is True and jeton in r.data["url"]
    assert client(monde.u[MED]).get(url).data["valide"] is True
    assert client(monde.u["medecin_chir"]).get(url).status_code == 403      # pas son rendez-vous
    assert client(monde.u[PAT]).get("/api/teleconsultation/inexistant/").status_code == 404


def test_rappel_sans_aucun_renseignement_clinique(monde):
    monde.rdv.motif = "Suivi oncologie - chimiothérapie"
    texte = texte_rappel(monde.rdv)
    for interdit in ("oncologie", "chimio", "Médecin", monde.medecin.last_name, "Pneumonie"):
        assert interdit not in texte
    assert "portail" in texte


def test_rappel_envoye_seulement_avec_consentement(monde):
    from django.core import mail

    from apps.portail.models import ConsentementEvenement
    from apps.rendezvous.taches import envoyer_rappels

    RendezVous.objects.filter(pk=monde.rdv.pk).update(debut=timezone.now() + timedelta(hours=2),
                                                      fin=timezone.now() + timedelta(hours=2, minutes=30))
    ConsentementEvenement.objects.create(patient=monde.patient, cree_par=monde.u[PAT], finalite="rappels_courriel",
                                         accorde=True, mode="portail")
    assert envoyer_rappels() == 1
    assert mail.outbox[0].to == ["tremblay@exemple.test"]
    assert envoyer_rappels() == 0                                           # pas de doublon


def test_calendrier_du_medecin(monde, client):
    rdvs = client(monde.u[MED]).get("/api/rendezvous/").data["results"]
    assert [r["id"] for r in rdvs] == [str(monde.rdv.pk)]
    assert client(monde.u["medecin_chir"]).get("/api/rendezvous/").data["results"] == []
