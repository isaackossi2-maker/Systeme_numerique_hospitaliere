from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone


@shared_task
def rapport_hebdomadaire_bris_de_verre():
    """Rappel hebdomadaire au RPRP : accès d'urgence non révisés (section 5.2)."""
    from apps.audit.models import AccesUrgence

    a_reviser = AccesUrgence.objects.filter(revise_le__isnull=True, debut__lte=timezone.now() - timedelta(hours=1))
    nombre = a_reviser.count()
    if nombre:
        send_mail(
            subject=f"[Vie privée] {nombre} accès d'urgence à réviser",
            message=f"{nombre} accès d'urgence attendent votre révision : "
                    f"{settings.URL_PORTAIL}/conformite/bris-de-verre",
            from_email=None,
            recipient_list=[settings.COURRIEL_RPRP],
        )
    return nombre
