"""
Fixtures pytest partagées : un petit « hôpital » fictif prêt pour les tests.

    monde.patient      : hospitalisé au lit MED-101 (service de médecine)
    monde.u[role]      : un utilisateur par rôle ; médecin et infirmier en médecine
    client(role)       : client API authentifié avec ce rôle
"""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.admissions import services as adm_services
from apps.commun import fabriques as f
from apps.comptes.models import Role
from apps.dme.models import NoteClinique, Prescription, ResultatExamen
from apps.referentiel.models import Medicament, PrincipeActif
from apps.rendezvous.models import PlageDisponibilite, RendezVous
from apps.stocks import services as stk_services
from apps.stocks.models import Article

TOUS_LES_ROLES = [r.value for r in Role]


@pytest.fixture
def monde(db):
    med = f.service("MED", "Médecine interne")
    chir = f.service("CHIR", "Chirurgie")
    lit1, lit2 = f.lit("101", med), f.lit("102", med)
    f.lit("201", chir)

    u = {}
    for role in TOUS_LES_ROLES:
        svc = med if role in (Role.MEDECIN.value, Role.INFIRMIER.value) else None
        u[role] = f.utilisateur(role, [role], svc)
    # Clinicien d'un AUTRE service : sert à tester le lien de soins.
    u["medecin_chir"] = f.utilisateur("medecin_chir", [Role.MEDECIN.value], chir)

    agent = u[Role.ADMISSION.value]
    patient = f.patient(agent, "Tremblay", courriel="tremblay@exemple.test")
    patient.compte = u[Role.PATIENT.value]
    patient.save()
    admission = adm_services.admettre(agent, patient, "Pneumonie", lit_id=lit1.pk)
    autre_patient = f.patient(agent, "Gagnon")   # non hospitalisé : aucun lien de soins

    amox = PrincipeActif.objects.create(nom="amoxicilline", classe="pénicillines")
    medicament = Medicament.objects.create(nom="Amoxicilline", forme="capsule", dosage="500 mg")
    medicament.principes_actifs.add(amox)
    paracetamol = PrincipeActif.objects.create(nom="acétaminophène", classe="analgésiques")
    tylenol = Medicament.objects.create(nom="Acétaminophène", forme="comprimé", dosage="500 mg")
    tylenol.principes_actifs.add(paracetamol)
    article = Article.objects.create(type="medicament", nom="Acétaminophène 500 mg", medicament=tylenol,
                                     unite="comprimé", seuil_alerte=5)
    lot = stk_services.recevoir(u[Role.STOCKS.value], article, "L-001", 10)

    medecin = u[Role.MEDECIN.value]
    prescription = Prescription.objects.create(
        cree_par=medecin, patient=patient, admission=admission, medicament=tylenol, dose="500 mg", voie="orale",
        frequence="q6h", debut=timezone.now())
    note = NoteClinique.objects.create(cree_par=medecin, patient=patient, type="evolution", contenu="Stable.",
                                       statut="signee", signee_le=timezone.now(), signee_par=medecin)
    resultat = ResultatExamen.objects.create(cree_par=medecin, patient=patient, type_examen="Hémoglobine",
                                             valeur="135", unite="g/L", preleve_le=timezone.now())
    demain = timezone.now().replace(hour=14, minute=0, second=0, microsecond=0) + timedelta(days=1)
    PlageDisponibilite.objects.create(medecin=medecin, debut=demain, fin=demain + timedelta(hours=3))
    rdv = RendezVous.objects.create(cree_par=agent, patient=patient, medecin=medecin, debut=demain,
                                    fin=demain + timedelta(minutes=30), type="virtuel")

    return SimpleNamespace(**locals())


@pytest.fixture
def client():
    def fabrique(utilisateur):
        c = APIClient()
        if utilisateur is not None:
            c.force_authenticate(utilisateur)
        return c
    return fabrique
