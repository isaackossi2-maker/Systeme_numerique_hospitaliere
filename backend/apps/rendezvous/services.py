from datetime import datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.rendezvous.models import PlageDisponibilite, RendezVous


def creneaux_libres(medecin, jour) -> list[dict]:
    """Découpe les plages du médecin en créneaux et retire ceux déjà réservés."""
    tz = timezone.get_current_timezone()
    debut_jour = timezone.make_aware(datetime.combine(jour, time.min), tz)
    fin_jour = debut_jour + timedelta(days=1)
    plages = PlageDisponibilite.objects.filter(medecin=medecin, debut__lt=fin_jour, fin__gt=debut_jour)
    occupes = list(
        RendezVous.objects.filter(medecin=medecin, debut__lt=fin_jour, fin__gt=debut_jour)
        .exclude(statut=RendezVous.Statut.ANNULE).values_list("debut", "fin")
    )
    maintenant = timezone.now()
    creneaux = []
    for plage in plages:
        duree = timedelta(minutes=plage.duree_rdv_minutes)
        t = max(plage.debut, debut_jour)
        while t + duree <= min(plage.fin, fin_jour):
            libre = t > maintenant and all(not (t < f and t + duree > d) for d, f in occupes)
            if libre:
                creneaux.append({"debut": t, "fin": t + duree, "virtuel_permis": plage.virtuel_permis})
            t += duree
    return creneaux


def _verifier_dans_plage(medecin, debut, fin, type_rdv):
    plage = PlageDisponibilite.objects.filter(medecin=medecin, debut__lte=debut, fin__gte=fin).first()
    if plage is None:
        raise ValidationError("Ce créneau ne fait pas partie des disponibilités du médecin.")
    if type_rdv == RendezVous.Type.VIRTUEL and not plage.virtuel_permis:
        raise ValidationError("La téléconsultation n'est pas offerte sur ce créneau.")
    if debut <= timezone.now():
        raise ValidationError("Impossible de réserver dans le passé.")


@transaction.atomic
def reserver(auteur, patient, medecin, debut, fin, type_rdv, motif="") -> RendezVous:
    """
    Pas de verrou explicite ici : la contrainte d'EXCLUSION de PostgreSQL
    garantit qu'un seul des deux patients simultanés obtient le créneau ;
    l'autre reçoit une IntegrityError => 409 « créneau vient d'être réservé ».
    """
    _verifier_dans_plage(medecin, debut, fin, type_rdv)
    return RendezVous.objects.create(
        cree_par=auteur, patient=patient, medecin=medecin, debut=debut, fin=fin, type=type_rdv, motif=motif,
    )


@transaction.atomic
def deplacer(rdv: RendezVous, debut, fin) -> RendezVous:
    if rdv.statut != RendezVous.Statut.PLANIFIE:
        raise ValidationError("Seul un rendez-vous planifié peut être modifié.")
    _verifier_dans_plage(rdv.medecin, debut, fin, rdv.type)
    rdv.debut, rdv.fin, rdv.rappel_envoye_le = debut, fin, None
    rdv.save()
    return rdv


def annuler(rdv: RendezVous) -> RendezVous:
    if rdv.statut != RendezVous.Statut.PLANIFIE:
        raise ValidationError("Ce rendez-vous ne peut plus être annulé.")
    rdv.statut = RendezVous.Statut.ANNULE
    rdv.save()
    return rdv
