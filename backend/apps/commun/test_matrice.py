"""
Tests de la matrice des rôles et permissions (sections 4 et 10.3).

Pour CHAQUE permission de la matrice et CHAQUE rôle, on appelle le vrai
point d'accès de l'API :
  - rôle autorisé      -> succès (2xx)
  - rôle non autorisé  -> 403, ET l'événement est journalisé (critère 3.1)

Si quelqu'un ajoute une permission à MATRICE sans ajouter son cas ici,
`test_toutes_les_permissions_sont_couvertes` échoue : impossible d'oublier.
"""
from datetime import timedelta

import pytest
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AccesUrgence, EvenementAudit
from apps.commun.permissions import MATRICE
from apps.comptes.models import Role
from conftest import TOUS_LES_ROLES


def _bris(m):
    return AccesUrgence.objects.create(clinicien=m.medecin, patient=m.autre_patient, justification="x" * 25,
                                       expire_le=timezone.now() + timedelta(hours=1)).pk


# permission -> (méthode, URL, données) ; m = le « monde » de test
CAS = {
    "comptes.gerer": lambda m: ("get", "/api/comptes/", None),
    "audit.consulter": lambda m: ("get", "/api/audit/evenements/", None),
    "patients.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/", None),
    "patients.ecrire": lambda m: ("patch", f"/api/patients/{m.patient.pk}/", {"telephone": "819-555-0100"}),
    "patients.activation_portail": lambda m: ("post", f"/api/patients/{m.autre_patient.pk}/code-activation/", None),
    "admissions.lire": lambda m: ("get", "/api/admissions/", None),
    "admissions.gerer": lambda m: ("post", f"/api/admissions/{m.admission.pk}/transferer/", {"lit": m.lit2.pk}),
    "admissions.conge": lambda m: ("post", f"/api/admissions/{m.admission.pk}/conge/", None),
    "lits.lire": lambda m: ("get", "/api/lits/", None),
    "notes.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/notes/", None),
    "notes.ecrire": lambda m: ("post", f"/api/patients/{m.patient.pk}/notes/",
                               {"type": "evolution", "contenu": "Patient afébrile."}),
    "diagnostics.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/diagnostics/", None),
    "diagnostics.ecrire": lambda m: ("post", f"/api/patients/{m.patient.pk}/diagnostics/",
                                     {"libelle": "Pneumonie", "code_cim10": "J18.9"}),
    "antecedents.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/antecedents/", None),
    "antecedents.ecrire": lambda m: ("post", f"/api/patients/{m.patient.pk}/antecedents/",
                                     {"type": "medical", "description": "Asthme"}),
    "allergies.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/allergies/", None),
    "allergies.ecrire": lambda m: ("post", f"/api/patients/{m.patient.pk}/allergies/",
                                   {"substance_libre": "Latex", "severite": "legere"}),
    "soins.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/signes-vitaux/", None),
    "soins.ecrire": lambda m: ("post", f"/api/patients/{m.patient.pk}/signes-vitaux/",
                               {"mesure_le": timezone.now().isoformat(), "temperature_c": "37.2"}),
    "prescriptions.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/prescriptions/", None),
    "prescriptions.ecrire": lambda m: ("post", f"/api/patients/{m.patient.pk}/prescriptions/", {
        "medicament": m.tylenol.pk, "dose": "500 mg", "voie": "orale", "frequence": "q6h",
        "debut": timezone.now().isoformat()}),
    "administrations.ecrire": lambda m: (
        "post", f"/api/patients/{m.patient.pk}/prescriptions/{m.prescription.pk}/administrer/",
        {"quantite": 1, "statut": "donnee"}),
    "resultats.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/resultats/", None),
    "resultats.ecrire": lambda m: ("post", f"/api/patients/{m.patient.pk}/resultats/{m.resultat.pk}/publier/", None),
    "rendezvous.lire": lambda m: ("get", "/api/rendezvous/", None),
    "rendezvous.gerer": lambda m: ("post", f"/api/rendezvous/{m.rdv.pk}/annuler/", None),
    "stocks.lire": lambda m: ("get", "/api/stocks/articles/", None),
    "stocks.ecrire": lambda m: ("post", "/api/stocks/articles/recevoir/",
                                {"article": m.article.pk, "numero_lot": "L-002", "quantite": 20}),
    "consentements.lire": lambda m: ("get", f"/api/patients/{m.patient.pk}/consentements/", None),
    "consentements.saisir": lambda m: ("post", f"/api/patients/{m.patient.pk}/consentements/",
                                       {"finalite": "rappels_courriel", "accorde": True}),
    "tableau.complet": lambda m: ("get", "/api/tableau/", None),
    "tableau.stocks": lambda m: ("get", "/api/tableau/", None),
    "bris_de_verre.declencher": lambda m: ("post", "/api/bris-de-verre/", {
        "patient": str(m.autre_patient.pk), "justification": "Patient inconscient à l'urgence, aucun proche."}),
    "bris_de_verre.reviser": lambda m: ("post", f"/api/bris-de-verre/{_bris(m)}/reviser/", {"decision": "justifie"}),
    "demandes.traiter": lambda m: ("get", "/api/conformite/demandes/", None),
    "incidents.gerer": lambda m: ("get", "/api/conformite/incidents/", None),
    "conservation.gerer": lambda m: ("get", "/api/conformite/conservation/", None),
    "portail.patient": lambda m: ("get", "/api/portail/resultats/", None),
}
# « tableau.complet » et « tableau.stocks » partagent le même point d'accès :
# la différence (contenu complet ou stocks seulement) est testée à part.
CAS_SPECIAUX = {"tableau.complet"}


def roles_autorises(permission):
    return {getattr(r, "value", r) for r in MATRICE[permission]}


def test_toutes_les_permissions_sont_couvertes():
    assert set(MATRICE) == set(CAS), f"Permissions sans test : {set(MATRICE) - set(CAS)}"


class _Annuler(Exception):
    pass


@pytest.mark.parametrize("permission", sorted(set(CAS) - CAS_SPECIAUX))
def test_matrice(monde, client, subtests, permission):
    """
    Un test par permission ; chaque rôle est un sous-test exécuté dans une
    transaction ANNULÉE ensuite (savepoint) : chaque rôle part du même état,
    sans reconstruire tout le jeu de données 8 fois.
    """
    autorises = roles_autorises(permission)
    if permission == "tableau.stocks":
        autorises = roles_autorises("tableau.stocks") | roles_autorises("tableau.complet")

    for role in TOUS_LES_ROLES:
        with subtests.test(role=role):
            try:
                with transaction.atomic():
                    methode, url, donnees = CAS[permission](monde)
                    reponse = getattr(client(monde.u[role]), methode)(url, donnees, format="json")
                    if role in autorises:
                        assert 200 <= reponse.status_code < 300, \
                            f"{role} devrait pouvoir « {permission} » : {reponse.status_code} {reponse.data}"
                    else:
                        assert reponse.status_code == 403, f"{role} ne devrait PAS pouvoir « {permission} »"
                        assert EvenementAudit.objects.filter(
                            utilisateur=monde.u[role], action=EvenementAudit.Action.ACCES_REFUSE,
                        ).exists(), "403 non journalisé"
                    raise _Annuler
            except _Annuler:
                pass


def test_tableau_complet_pour_la_direction_stocks_seulement_pour_le_gestionnaire(monde, client):
    complet = client(monde.u[Role.DIRECTION.value]).get("/api/tableau/").data
    stocks = client(monde.u[Role.STOCKS.value]).get("/api/tableau/").data
    assert "occupation_lits" in complet and "ruptures_stock" in complet
    assert set(stocks) == {"ruptures_stock"}


def test_sans_jeton_401(monde, client):
    assert client(None).get(f"/api/patients/{monde.patient.pk}/notes/").status_code == 401


def test_action_non_declaree_est_refusee_par_defaut(monde, client):
    """Principe « refus par défaut » : DELETE n'est déclaré nulle part sur le DME."""
    reponse = client(monde.u[Role.MEDECIN.value]).delete(f"/api/patients/{monde.patient.pk}/notes/{monde.note.pk}/")
    assert reponse.status_code in (403, 405)
