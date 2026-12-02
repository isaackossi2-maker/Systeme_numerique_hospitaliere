"""
Écriture dans le journal d'audit et dans l'historique (section 5.2).

Règle : on journalise des MÉTADONNÉES (qui, quoi, quel dossier, quand),
jamais le contenu clinique lui-même.
"""
import json
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.forms.models import model_to_dict

from apps.audit.models import EvenementAudit, Historique


def _ip(request):
    # Derrière l'ingress, l'IP réelle arrive dans X-Forwarded-For. On ne fait
    # confiance à cet en-tête que si NUM_PROXIES est configuré (sinon un
    # client pourrait falsifier son IP dans le journal).
    from django.conf import settings

    if settings.NUM_PROXIES and (xff := request.META.get("HTTP_X_FORWARDED_FOR")):
        ips = [ip.strip() for ip in xff.split(",")]
        return ips[-settings.NUM_PROXIES] if len(ips) >= settings.NUM_PROXIES else ips[0]
    return request.META.get("REMOTE_ADDR")


def journaliser(request, action, ressource_type="", ressource_id="", patient_id=None, **details):
    utilisateur = request.user if request and getattr(request.user, "is_authenticated", False) else None
    return EvenementAudit.objects.create(
        utilisateur=utilisateur,
        roles=sorted(utilisateur.roles) if utilisateur else [],
        action=action,
        ressource_type=ressource_type,
        ressource_id=str(ressource_id or ""),
        patient_id=patient_id,
        adresse_ip=_ip(request) if request else None,
        details=details,
    )


def _serialisable(valeur):
    if isinstance(valeur, (datetime, date)):
        return valeur.isoformat()
    if isinstance(valeur, (UUID, Decimal)):
        return str(valeur)
    return valeur


def instantane(instance) -> dict:
    return {k: _serialisable(v) for k, v in model_to_dict(instance).items()}


def historiser(auteur, instance, avant: dict, apres: dict):
    """Enregistre l'ancienne et la nouvelle valeur des champs modifiés (section 3.3)."""
    changements = {
        champ: {"avant": avant.get(champ), "apres": apres.get(champ)}
        for champ in apres
        if avant.get(champ) != apres.get(champ)
    }
    if changements:
        Historique.objects.create(
            auteur=auteur,
            ressource_type=instance._meta.label,
            ressource_id=str(instance.pk),
            changements_json=json.dumps(changements, ensure_ascii=False),
        )
    return changements
