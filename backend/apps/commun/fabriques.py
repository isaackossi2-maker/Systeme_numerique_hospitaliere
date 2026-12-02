"""Petites fonctions pour créer des données FICTIVES dans les tests."""
from datetime import date

from django.utils import timezone

from apps.admissions.models import Admission
from apps.comptes.models import Utilisateur
from apps.etablissement.models import Lit, Service

_compteur = {"nam": 0}


def service(code="MED", nom="Médecine interne"):
    return Service.objects.get_or_create(code=code, defaults={"nom": nom})[0]


def utilisateur(nom="clinicien", roles=(), service=None):
    # Pas de mot de passe local : l'authentification passe par Keycloak. (Et hacher un
    # mot de passe avec PBKDF2 coûte volontairement cher : des tests 10x plus lents.)
    u = Utilisateur.objects.create_user(username=nom, password=None, first_name=nom.capitalize(),
                                        last_name="Test", service=service)
    if roles:
        u.definir_roles(roles)
    return u


def lit(numero="101", svc=None):
    return Lit.objects.create(service=svc or service(), numero=numero)


def patient(auteur, nom="Fictif", nam=None, **kwargs):
    from apps.patients.models import Patient

    if nam is None:
        _compteur["nam"] += 1
        nam = f"FICT{_compteur['nam']:08d}"
    valeurs = {"prenom": "Test", "date_naissance": date(1980, 1, 1), "sexe": "X", **kwargs}
    return Patient.objects.create(cree_par=auteur, nom=nom, nam=nam, **valeurs)


def admission(auteur, pat):
    return Admission.objects.create(cree_par=auteur, patient=pat, motif="Test", arrivee_le=timezone.now())
