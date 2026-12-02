from rest_framework import mixins, serializers, viewsets

from apps.audit.models import EvenementAudit
from apps.commun.journal import journaliser
from apps.conformite.models import IncidentConfidentialite, PolitiqueConservation


class IncidentSerializer(serializers.ModelSerializer):
    class Meta:
        model = IncidentConfidentialite
        fields = ["id", "detecte_le", "description", "renseignements_vises", "nb_personnes_visees",
                  "risque_prejudice_serieux", "mesures_prises", "cai_avisee_le", "personnes_avisees_le", "clos_le",
                  "cree_le"]

    def validate(self, d):
        inst = self.instance
        grave = d.get("risque_prejudice_serieux", getattr(inst, "risque_prejudice_serieux", False))
        clos = d.get("clos_le", getattr(inst, "clos_le", None))
        cai = d.get("cai_avisee_le", getattr(inst, "cai_avisee_le", None))
        pers = d.get("personnes_avisees_le", getattr(inst, "personnes_avisees_le", None))
        if clos and grave and not (cai and pers):
            raise serializers.ValidationError(
                "Incident à risque de préjudice sérieux : avisez la CAI et les personnes concernées avant de le clore.")
        return d


class IncidentVue(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Registre des incidents (Loi 25). Pas de suppression : un registre se conserve."""

    serializer_class = IncidentSerializer
    queryset = IncidentConfidentialite.objects.all()
    http_method_names = ["get", "post", "patch", "head", "options"]
    permissions_par_action = dict.fromkeys(["list", "create", "partial_update"], "incidents.gerer")

    def perform_create(self, serializer):
        incident = serializer.save(cree_par=self.request.user)
        journaliser(self.request, EvenementAudit.Action.CREATION, "conformite.Incident", incident.pk)

    def perform_update(self, serializer):
        incident = serializer.save()
        journaliser(self.request, EvenementAudit.Action.MODIFICATION, "conformite.Incident", incident.pk)


class PolitiqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = PolitiqueConservation
        fields = ["id", "type_donnee", "duree_annees", "action", "justification", "modifie_le"]


class PolitiqueVue(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = PolitiqueSerializer
    queryset = PolitiqueConservation.objects.all()
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]
    permissions_par_action = dict.fromkeys(["list", "create", "partial_update"], "conservation.gerer")
