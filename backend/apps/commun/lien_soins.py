"""
Lien de soins : À QUELS patients un clinicien a-t-il accès ? (sections 4 et 5.2)

Le rôle dit QUOI on peut faire (lire des notes). Le lien de soins dit SUR
QUI. Un médecin a le droit de lire des notes, mais seulement celles de
ses patients :

    1. patients hospitalisés dans SON service (lit actuel dans ce service) ;
    2. patients qui lui sont explicitement ASSIGNÉS (AssignationSoins) ;
    3. sinon : accès d'urgence (« bris de verre ») actif, justifié, limité
       dans le temps, et tracé.

Les rôles non cliniques n'ont pas accès au DME du tout (la matrice les
bloque avant même d'arriver ici).
"""
from django.db.models import Q
from django.utils import timezone

from apps.admissions.models import AffectationLit, AssignationSoins
from apps.audit.models import AccesUrgence
from apps.comptes.models import ROLES_CLINIQUES


class RaisonAcces:
    SERVICE = "service"
    ASSIGNATION = "assignation"
    BRIS_DE_VERRE = "bris_de_verre"


def raison_acces(utilisateur, patient) -> str | None:
    """Renvoie POURQUOI l'accès est permis, ou None s'il ne l'est pas."""
    if not (utilisateur.roles & ROLES_CLINIQUES):
        return None
    if utilisateur.service_id and AffectationLit.objects.filter(
        admission__patient=patient, fin__isnull=True, lit__service_id=utilisateur.service_id,
    ).exists():
        return RaisonAcces.SERVICE
    if AssignationSoins.objects.filter(
        admission__patient=patient, admission__date_conge__isnull=True, clinicien=utilisateur, fin__isnull=True,
    ).exists():
        return RaisonAcces.ASSIGNATION
    if AccesUrgence.objects.filter(clinicien=utilisateur, patient=patient, expire_le__gt=timezone.now()).exists():
        return RaisonAcces.BRIS_DE_VERRE
    return None


def filtre_patients_accessibles(utilisateur) -> Q:
    """Le même calcul, sous forme de filtre SQL pour lister « mes patients »."""
    maintenant = timezone.now()
    filtre = Q(pk__in=[])  # rien par défaut
    if utilisateur.service_id:
        filtre |= Q(admissions__affectations__fin__isnull=True,
                    admissions__affectations__lit__service_id=utilisateur.service_id)
    filtre |= Q(admissions__date_conge__isnull=True,
                admissions__assignations__clinicien=utilisateur,
                admissions__assignations__fin__isnull=True)
    filtre |= Q(pk__in=AccesUrgence.objects.filter(clinicien=utilisateur, expire_le__gt=maintenant)
                .values("patient_id"))
    return filtre
