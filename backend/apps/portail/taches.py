from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone


@shared_task
def signaler_echeances():
    """Avertit le RPRP des demandes Loi 25 qui arrivent à échéance (5 jours) ou sont en retard."""
    from apps.portail.models import DemandeDroit

    ouvertes = DemandeDroit.objects.filter(statut__in=[DemandeDroit.Statut.RECUE, DemandeDroit.Statut.EN_TRAITEMENT])
    bientot = ouvertes.filter(echeance__lte=timezone.now() + timedelta(days=5))
    nombre = bientot.count()
    if nombre:
        en_retard = bientot.filter(echeance__lt=timezone.now()).count()
        send_mail(
            subject=f"[Loi 25] {nombre} demande(s) à traiter bientôt ({en_retard} en retard)",
            message=f"Consultez le suivi des demandes : {settings.URL_PORTAIL}/conformite/demandes",
            from_email=None,
            recipient_list=[settings.COURRIEL_RPRP],
        )
    return nombre
