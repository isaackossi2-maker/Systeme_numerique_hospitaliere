"""
Vues de base pour tout ce qui touche au dossier d'un patient.

Chaque requête sur /api/patients/<id>/... passe par trois contrôles :

    1. AUTHENTIFICATION  : jeton Keycloak valide ?          sinon 401
    2. RÔLE (matrice)    : ce rôle peut-il faire ça ?        sinon 403 + journal
    3. LIEN DE SOINS     : ce patient est-il le sien ?       sinon 403 + journal

Et si tout passe : la consultation est JOURNALISÉE (section 3.3 : « toute
consultation du dossier apparaît dans le journal d'audit »).
"""
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from rest_framework import mixins, viewsets
from rest_framework.exceptions import PermissionDenied

from apps.admissions.models import Admission
from apps.audit.models import EvenementAudit
from apps.commun.journal import historiser, instantane, journaliser
from apps.commun.lien_soins import raison_acces
from apps.commun.permissions import PermissionMatrice
from apps.patients.models import Patient


class VueDossierPatient(viewsets.GenericViewSet):
    permission_classes = [PermissionMatrice]
    # Nom lisible de la ressource pour le journal, ex. « dme.NoteClinique ».
    ressource_audit = ""

    @cached_property
    def patient(self) -> Patient:
        return get_object_or_404(Patient, pk=self.kwargs["patient_pk"])

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)   # authentification + matrice
        self.raison_acces = raison_acces(request.user, self.patient)
        if self.raison_acces is None:
            journaliser(request, EvenementAudit.Action.ACCES_REFUSE, self.ressource_audit,
                        patient_id=self.patient.pk, motif="aucun_lien_de_soins")
            request.acces_refuse_journalise = True
            raise PermissionDenied(
                "Aucun lien de soins avec ce patient. En cas d'urgence, utilisez l'accès d'urgence (bris de verre)."
            )

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if request.method == "GET" and response.status_code == 200 and getattr(self, "raison_acces", None):
            journaliser(
                request, EvenementAudit.Action.CONSULTATION, self.ressource_audit,
                ressource_id=self.kwargs.get("pk", ""), patient_id=self.patient.pk, raison=self.raison_acces,
            )
        return response

    def admission_en_cours(self):
        return Admission.objects.filter(patient=self.patient, date_conge__isnull=True).first()


class VueElementDossier(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, VueDossierPatient,
):
    """Liste / lecture / création / modification d'un élément du DME, avec historisation."""

    http_method_names = ["get", "post", "patch", "head", "options"]   # jamais de DELETE sur le DME

    def get_queryset(self):
        modele = self.serializer_class.Meta.model
        # Un ordre stable est indispensable à une pagination fiable.
        return modele.objects.filter(patient=self.patient).order_by(*(modele._meta.ordering or ["-cree_le"]))

    @transaction.atomic   # savepoint : une contrainte violée n'empoisonne pas la transaction englobante
    def perform_create(self, serializer):
        objet = serializer.save(patient=self.patient, cree_par=self.request.user, admission=self.admission_en_cours())
        journaliser(self.request, EvenementAudit.Action.CREATION, self.ressource_audit, objet.pk, self.patient.pk)

    @transaction.atomic
    def perform_update(self, serializer):
        avant = instantane(serializer.instance)
        objet = serializer.save()
        champs = historiser(self.request.user, objet, avant, instantane(objet))
        journaliser(self.request, EvenementAudit.Action.MODIFICATION, self.ressource_audit, objet.pk,
                    self.patient.pk, champs=sorted(champs))
