from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.formats import date_format


def texte_rappel(rdv) -> str:
    """
    Section 3.4 : AUCUN renseignement clinique dans le courriel. Pas de motif,
    pas de spécialité, pas de nom de service (« oncologie » en dit trop).
    Un courriel peut être lu par d'autres personnes que le patient.
    """
    quand = date_format(timezone.localtime(rdv.debut), "l j F Y à H:i")
    forme = "en téléconsultation" if rdv.type == "virtuel" else "à l'Hôpital Saint-Charles"
    return (
        f"Bonjour,\n\nVous avez un rendez-vous {forme} le {quand}.\n"
        f"Pour le consulter, le modifier ou l'annuler, connectez-vous à votre portail : {settings.URL_PORTAIL}\n\n"
        "Ce message est automatique, merci de ne pas y répondre."
    )


@shared_task
def envoyer_rappels():
    """Rappel ~24 h avant, seulement si le patient a consenti aux rappels par courriel."""
    from apps.portail.models import Finalite, a_consenti
    from apps.rendezvous.models import RendezVous

    maintenant = timezone.now()
    a_rappeler = RendezVous.objects.filter(
        statut=RendezVous.Statut.PLANIFIE, rappel_envoye_le__isnull=True,
        debut__gt=maintenant, debut__lte=maintenant + timedelta(hours=24),
    ).select_related("patient")
    envoyes = 0
    for rdv in a_rappeler:
        if rdv.patient.courriel and a_consenti(rdv.patient, Finalite.RAPPELS_COURRIEL):
            send_mail("Rappel de rendez-vous", texte_rappel(rdv), None, [rdv.patient.courriel])
            envoyes += 1
        rdv.rappel_envoye_le = maintenant      # traité, même sans envoi (pas de nouvel essai)
        rdv.save(update_fields=["rappel_envoye_le", "modifie_le"])
    return envoyes
