"""
Gestion centralisée des erreurs de l'API.

- 403 : toujours journalisé (critère d'acceptation 3.1).
- IntegrityError (contrainte de la base violée) : 409 Conflict avec un
  message clair, JAMAIS le message SQL brut (il révèle la structure de la
  base : OWASP « Security Misconfiguration »).
- Erreur métier (ValidationError Django) : 400 avec le message.
"""
import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from psycopg.errors import CheckViolation
from rest_framework import exceptions, status
from rest_framework.views import exception_handler

from apps.audit.models import EvenementAudit
from apps.comptes.keycloak_admin import ErreurKeycloak

journal = logging.getLogger(__name__)

# Contrainte violée -> message compréhensible pour l'utilisateur.
MESSAGES_CONTRAINTES = {
    "un_patient_actif_par_lit": "Ce lit vient d'être attribué à un autre patient. Choisissez un autre lit.",
    "un_lit_actif_par_admission": "Ce patient occupe déjà un lit.",
    "une_admission_active_par_patient": "Ce patient a déjà une admission en cours.",
    "rdv_sans_chevauchement_par_medecin": "Ce créneau vient d'être réservé. Choisissez un autre créneau.",
    "plages_sans_chevauchement": "Cette plage chevauche une plage existante.",
    "lot_quantite_non_negative": "Stock insuffisant pour cette sortie.",
    "nam_empreinte": "Un patient avec ce numéro d'assurance maladie existe déjà.",
    "lot_unique_par_article": "Ce numéro de lot existe déjà pour cet article.",
}


class Conflit(exceptions.APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Conflit avec l'état actuel des données. Rafraîchissez et réessayez."
    default_code = "conflit"


class ServiceIdentiteIndisponible(exceptions.APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "Le service d'identité est indisponible. Réessayez plus tard."
    default_code = "service_identite"


def gestionnaire_exceptions(exc, context):
    request = context.get("request")

    if isinstance(exc, IntegrityError):
        texte = str(exc)
        message = next((m for nom, m in MESSAGES_CONTRAINTES.items() if nom in texte), None)
        journal.info("Contrainte violée : %s", texte.splitlines()[0] if texte else "")
        if message:
            exc = Conflit(message)
        elif isinstance(exc.__cause__, CheckViolation):
            # Une contrainte CHECK (ex. saturation <= 100) : la SAISIE est invalide -> 400.
            exc = exceptions.ValidationError({"detail": "Une valeur saisie est hors des limites permises."})
        else:
            # Une contrainte UNIQUE / d'exclusion : conflit avec l'état actuel -> 409.
            exc = Conflit()

    elif isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError({"detail": exc.messages})

    elif isinstance(exc, ErreurKeycloak):
        # Doublon (nom d'utilisateur, courriel) -> 409 ; autre refus du service d'identité -> 502.
        exc = Conflit(str(exc)) if exc.statut == 409 else ServiceIdentiteIndisponible(str(exc))

    reponse = exception_handler(exc, context)

    if isinstance(exc, exceptions.PermissionDenied) and request is not None:
        if not getattr(request, "acces_refuse_journalise", False):
            from apps.commun.journal import journaliser

            vue = context.get("view")
            journaliser(
                request, EvenementAudit.Action.ACCES_REFUSE,
                ressource_type=type(vue).__name__ if vue else "",
                methode=request.method, chemin=request.path,
                permission=getattr(request, "permission_verifiee", None),
            )
    return reponse
