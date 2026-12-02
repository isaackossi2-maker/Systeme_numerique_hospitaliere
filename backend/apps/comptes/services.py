"""
Gestion des comptes du personnel par l'administrateur système (rôle admin_ti).

Règles de sécurité :
  - Keycloak reste la source de vérité : chaque changement y est fait D'ABORD ;
    si Keycloak refuse, rien n'est modifié localement (transaction annulée).
  - L'administrateur ne connaît jamais les mots de passe : il INVITE.
  - Séparation des tâches : on ne modifie ni ses propres rôles, ni son propre compte.
  - On ne retire jamais le dernier administrateur système actif (sinon plus
    personne ne peut gérer les comptes).
  - Le rôle « patient » ne s'attribue pas ici : il découle de l'inscription au portail.
"""
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.comptes.keycloak_admin import client_admin
from apps.comptes.models import ROLES_PERSONNEL, Role, Utilisateur


def _verifier_roles(roles):
    roles = {str(getattr(r, "value", r)) for r in roles}
    if not roles:
        raise ValidationError("Choisissez au moins un rôle.")
    if not roles <= ROLES_PERSONNEL:
        raise ValidationError("Seuls des rôles du personnel peuvent être attribués par invitation.")
    return roles


def _verifier_dernier_admin(compte, roles_apres=None, actif_apres=True):
    if Role.ADMIN_TI.value not in compte.roles:
        return
    reste_admin = actif_apres and (roles_apres is None or Role.ADMIN_TI.value in roles_apres)
    autres = Utilisateur.objects.filter(groups__name=Role.ADMIN_TI.value, is_active=True).exclude(pk=compte.pk)
    if not reste_admin and not autres.exists():
        raise ValidationError("Impossible : ce compte est le dernier administrateur système actif.")


def _verifier_pas_soi_meme(auteur, compte):
    if auteur.pk == compte.pk:
        raise ValidationError("Vous ne pouvez pas modifier votre propre compte (séparation des tâches).")


@transaction.atomic
def inviter(auteur, nom_utilisateur, courriel, prenom, nom, roles, service=None) -> Utilisateur:
    roles = _verifier_roles(roles)
    if Utilisateur.objects.filter(username=nom_utilisateur).exists():
        raise ValidationError("Ce nom d'utilisateur existe déjà.")
    kc = client_admin()
    keycloak_id = kc.creer_utilisateur(nom_utilisateur, courriel, prenom, nom)
    try:
        kc.definir_roles(keycloak_id, roles)
        compte = Utilisateur(username=nom_utilisateur, email=courriel, first_name=prenom, last_name=nom,
                             keycloak_id=keycloak_id, service=service)
        compte.set_unusable_password()
        compte.save()
        compte.definir_roles(roles)
        kc.envoyer_invitation(keycloak_id)
    except Exception:
        # Deux systèmes, pas de transaction commune : si une étape échoue, on DÉFAIT ce qui a été
        # fait dans Keycloak (action compensatoire). La base locale, elle, est annulée par la transaction.
        kc.supprimer_utilisateur(keycloak_id)
        raise
    return compte


@transaction.atomic
def modifier(auteur, compte, roles=None, service=None, changer_service=False, prenom=None, nom=None):
    _verifier_pas_soi_meme(auteur, compte)
    kc = client_admin()
    if prenom is not None or nom is not None:
        compte.first_name = prenom if prenom is not None else compte.first_name
        compte.last_name = nom if nom is not None else compte.last_name
        kc.modifier_utilisateur(compte.keycloak_id, prenom=compte.first_name, nom=compte.last_name)
    if changer_service:
        compte.service = service
    compte.save()
    if roles is not None:
        roles = _verifier_roles(roles)
        _verifier_dernier_admin(compte, roles_apres=roles)
        kc.definir_roles(compte.keycloak_id, roles)
        compte.definir_roles(roles)
    return compte


@transaction.atomic
def definir_actif(auteur, compte, actif: bool):
    _verifier_pas_soi_meme(auteur, compte)
    if not actif:
        _verifier_dernier_admin(compte, actif_apres=False)
    if compte.keycloak_id:
        client_admin().definir_actif(compte.keycloak_id, actif)   # bloque la CONNEXION, pas seulement l'API
    compte.is_active = actif
    compte.save(update_fields=["is_active"])
    return compte


def renvoyer_invitation(auteur, compte):
    if not compte.keycloak_id:
        raise ValidationError("Ce compte n'est pas relié au service d'identité.")
    client_admin().envoyer_invitation(compte.keycloak_id)


def reinitialiser_2fa(auteur, compte) -> int:
    """Téléphone perdu : la personne devra reconfigurer sa 2FA à la prochaine connexion."""
    _verifier_pas_soi_meme(auteur, compte)
    if not compte.keycloak_id:
        raise ValidationError("Ce compte n'est pas relié au service d'identité.")
    return client_admin().reinitialiser_2fa(compte.keycloak_id)
