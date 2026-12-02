from django.db.models import Prefetch
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.admissions import services
from apps.admissions.models import Admission, AffectationLit
from apps.admissions.serializers import (
    AdmettreSerializer,
    AdmissionSerializer,
    AssignerSerializer,
    LitEtatSerializer,
    ServiceSerializer,
    TransfererSerializer,
)
from apps.audit.models import EvenementAudit
from apps.commun.journal import journaliser
from apps.commun.lien_soins import raison_acces
from apps.comptes.models import Role
from apps.etablissement.models import Lit, Service


class ServiceVue(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = Service.objects.filter(actif=True)
    serializer_class = ServiceSerializer
    pagination_class = None
    permissions_par_action = {"list": ("lits.lire", "tableau.complet", "rendezvous.lire")}


class LitVue(mixins.ListModelMixin, viewsets.GenericViewSet):
    """État des lits par service, en temps réel (le front rafraîchit périodiquement)."""

    serializer_class = LitEtatSerializer
    pagination_class = None
    permissions_par_action = {"list": "lits.lire"}

    def get_queryset(self):
        qs = Lit.objects.select_related("service").prefetch_related(
            Prefetch(
                "affectations",
                queryset=AffectationLit.objects.filter(fin__isnull=True).select_related("admission__patient"),
                to_attr="affectations_actives",
            )
        )
        if service := self.request.query_params.get("service"):
            qs = qs.filter(service_id=service)
        return qs


class AdmissionVue(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AdmissionSerializer
    permissions_par_action = {
        "list": "admissions.lire",
        "retrieve": "admissions.lire",
        "create": "admissions.gerer",
        "transferer": "admissions.gerer",
        "assigner": "admissions.gerer",
        "conge": "admissions.conge",
    }

    def get_queryset(self):
        qs = Admission.objects.select_related("patient").prefetch_related("affectations__lit__service")
        if self.request.query_params.get("toutes") != "1":
            qs = qs.filter(date_conge__isnull=True)
        if service := self.request.query_params.get("service"):
            qs = qs.filter(affectations__fin__isnull=True, affectations__lit__service_id=service)
        return qs

    def create(self, request):
        entree = AdmettreSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        admission = services.admettre(request.user, d["patient"], d["motif"], d.get("arrivee_le"), d.get("lit"))
        journaliser(request, EvenementAudit.Action.CREATION, "admissions.Admission", admission.pk, admission.patient_id)
        return Response(self._detail(admission), status=201)

    @action(detail=True, methods=["post"])
    def transferer(self, request, pk=None):
        admission = self.get_object()
        entree = TransfererSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        services.affecter_lit(request.user, admission, entree.validated_data["lit"],
                              entree.validated_data.get("motif", ""))
        journaliser(request, EvenementAudit.Action.MODIFICATION, "admissions.Admission", admission.pk,
                    admission.patient_id, operation="transfert")
        return Response(self._detail(admission))

    @action(detail=True, methods=["post"])
    def conge(self, request, pk=None):
        admission = self.get_object()
        # Un médecin ne donne congé qu'à SES patients (lien de soins).
        if Role.ADMISSION.value not in request.user.roles and raison_acces(request.user, admission.patient) is None:
            raise PermissionDenied("Aucun lien de soins avec ce patient.")
        services.donner_conge(request.user, admission)
        journaliser(request, EvenementAudit.Action.MODIFICATION, "admissions.Admission", admission.pk,
                    admission.patient_id, operation="conge")
        return Response(self._detail(admission))

    @action(detail=True, methods=["post"])
    def assigner(self, request, pk=None):
        admission = self.get_object()
        entree = AssignerSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        services.assigner(request.user, admission, entree.validated_data["clinicien"])
        return Response(self._detail(admission))

    def _detail(self, admission):
        admission = self.get_queryset().model.objects.prefetch_related("affectations__lit__service").get(
            pk=admission.pk)
        return AdmissionSerializer(admission).data
