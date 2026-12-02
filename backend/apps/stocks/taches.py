from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail


@shared_task
def notifier_alerte(alerte_id):
    """Notification au gestionnaire des stocks (section 3.5). Aucune donnée patient."""
    from apps.stocks.models import AlerteStock

    alerte = AlerteStock.objects.select_related("article").get(pk=alerte_id)
    send_mail(
        subject=f"[Stocks] Seuil d'alerte atteint : {alerte.article.nom}",
        message=(
            f"L'article « {alerte.article.nom} » est à {alerte.quantite_au_declenchement} "
            f"{alerte.article.unite}(s), sous le seuil de {alerte.article.seuil_alerte}.\n"
            f"Consultez la plateforme : {settings.URL_PORTAIL}/stocks"
        ),
        from_email=None,
        recipient_list=[settings.COURRIEL_GESTIONNAIRE_STOCKS],
        fail_silently=False,
    )
