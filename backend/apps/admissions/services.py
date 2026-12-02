"""
Logique métier des admissions.

Les vues (HTTP) restent minces : elles valident l'entrée puis appellent ces
fonctions. Avantages : logique testable sans HTTP, réutilisable (script,
tâche Celery), et les transactions sont visibles en un seul endroit.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.admissions.models import Admission, AffectationLit, AssignationSoins
from apps.etablissement.models import Lit


@transaction.atomic
def affecter_lit(auteur, admission: Admission, lit_id, motif: str = "") -> AffectationLit:
    """
    Attribue un lit (admission) ou change de lit (transfert).

    Deux couches de protection contre la double attribution :
      1. select_for_update() : verrou sur la ligne du lit. Une 2e transaction
         qui veut ce lit ATTEND la fin de la 1re, puis voit le lit occupé
         => message clair.
      2. La contrainte unique partielle `un_patient_actif_par_lit` : le filet
         de sécurité si un autre chemin de code oubliait le verrou
         => IntegrityError => HTTP 409.
    """
    if admission.date_conge is not None:
        raise ValidationError("Ce patient a déjà reçu son congé.")
    lit = Lit.objects.select_for_update().get(pk=lit_id)
    if not lit.en_service:
        raise ValidationError("Ce lit est hors service.")
    if lit.affectations.filter(fin__isnull=True).exists():
        raise ValidationError("Ce lit est déjà occupé.")

    maintenant = timezone.now()
    courante = admission.affectations.select_for_update().filter(fin__isnull=True).first()
    if courante:
        if courante.lit_id == lit.pk:
            raise ValidationError("Le patient occupe déjà ce lit.")
        courante.fin = maintenant           # transfert : on ferme l'ancienne période
        courante.save(update_fields=["fin", "modifie_le"])
    return AffectationLit.objects.create(
        cree_par=auteur, admission=admission, lit=lit, debut=maintenant, motif_transfert=motif,
    )


@transaction.atomic
def admettre(auteur, patient, motif: str, arrivee_le=None, lit_id=None) -> Admission:
    admission = Admission.objects.create(
        cree_par=auteur, patient=patient, motif=motif, arrivee_le=arrivee_le or timezone.now(),
    )
    if lit_id:
        affecter_lit(auteur, admission, lit_id)
    return admission


@transaction.atomic
def donner_conge(auteur, admission: Admission) -> Admission:
    admission = Admission.objects.select_for_update().get(pk=admission.pk)
    if admission.date_conge is not None:
        raise ValidationError("Ce patient a déjà reçu son congé.")
    maintenant = timezone.now()
    admission.affectations.filter(fin__isnull=True).update(fin=maintenant)
    admission.assignations.filter(fin__isnull=True).update(fin=maintenant)
    admission.date_conge = maintenant
    admission.conge_par = auteur
    admission.save(update_fields=["date_conge", "conge_par", "modifie_le"])
    return admission


def assigner(auteur, admission: Admission, clinicien) -> AssignationSoins:
    from apps.comptes.models import ROLES_CLINIQUES

    if not (clinicien.roles & ROLES_CLINIQUES):
        raise ValidationError("Seul un médecin ou un infirmier peut être assigné à un patient.")
    return AssignationSoins.objects.create(
        cree_par=auteur, admission=admission, clinicien=clinicien, debut=timezone.now(),
    )
