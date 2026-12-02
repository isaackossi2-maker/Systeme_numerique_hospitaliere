from datetime import timedelta

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AccesUrgence, EvenementAudit
from apps.commun.journal import journaliser
from apps.patients.models import Patient


class EvenementSerializer(serializers.ModelSerializer):
    utilisateur = serializers.CharField(source="utilisateur.username", default=None)

    class Meta:
        model = EvenementAudit
        fields = ["id", "horodatage", "utilisateur", "roles", "action", "ressource_type", "ressource_id",
                  "patient_id", "adresse_ip", "details"]


class EvenementAuditVue(mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    Consultation du journal (Admin TI, RPRP). Lecture seule : aucune route
    de modification n'existe, et le modèle refuse de toute façon.
    L'Admin TI voit QUI a accédé à QUEL identifiant de dossier, jamais le contenu.
    """

    serializer_class = EvenementSerializer
    permissions_par_action = {"list": "audit.consulter"}

    def get_queryset(self):
        qs = EvenementAudit.objects.select_related("utilisateur")
        p = self.request.query_params
        if v := p.get("action"):
            qs = qs.filter(action=v)
        if v := p.get("utilisateur"):
            qs = qs.filter(utilisateur__username=v)
        if v := p.get("patient"):
            qs = qs.filter(patient_id=v)
        if v := p.get("depuis"):
            qs = qs.filter(horodatage__gte=v)
        return qs


class AccesUrgenceSerializer(serializers.ModelSerializer):
    clinicien_nom = serializers.SerializerMethodField()
    patient_nom = serializers.SerializerMethodField()
    revise_par_nom = serializers.CharField(source="revise_par.username", default=None, read_only=True)
    actif = serializers.SerializerMethodField()

    class Meta:
        model = AccesUrgence
        fields = ["id", "clinicien_nom", "patient", "patient_nom", "justification", "debut", "expire_le", "actif",
                  "revise_par_nom", "revise_le", "decision", "commentaire_revision"]
        read_only_fields = ["debut", "expire_le", "revise_le", "decision", "commentaire_revision"]

    def get_clinicien_nom(self, a):
        return a.clinicien.get_full_name() or a.clinicien.username

    def get_patient_nom(self, a):
        return str(a.patient)

    def get_actif(self, a):
        return a.expire_le > timezone.now()

    def validate_justification(self, valeur):
        if len(valeur.strip()) < 20:
            raise serializers.ValidationError("Justification trop courte : décrivez la situation (20 caractères min.).")
        return valeur.strip()


class RevisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=AccesUrgence.Decision.choices)
    commentaire = serializers.CharField(required=False, allow_blank=True)


class AccesUrgenceVue(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """
    Bris de verre (section 5.2) :
      POST   : le clinicien déclenche un accès, AVEC justification ; il expire seul.
      GET    : le clinicien voit les siens ; le RPRP voit tout pour la revue hebdomadaire.
      reviser: le RPRP rend sa décision.
    """

    serializer_class = AccesUrgenceSerializer
    permissions_par_action = {
        "list": ("bris_de_verre.declencher", "bris_de_verre.reviser"),
        "create": "bris_de_verre.declencher",
        "reviser": "bris_de_verre.reviser",
    }

    def get_queryset(self):
        qs = AccesUrgence.objects.select_related("clinicien", "patient", "revise_par")
        from apps.commun.permissions import a_permission

        if not a_permission(self.request.user, "bris_de_verre.reviser"):
            qs = qs.filter(clinicien=self.request.user)
        if self.request.query_params.get("a_reviser") == "1":
            qs = qs.filter(revise_le__isnull=True)
        return qs

    def perform_create(self, serializer):
        patient: Patient = serializer.validated_data["patient"]
        acces = serializer.save(
            clinicien=self.request.user,
            expire_le=timezone.now() + timedelta(minutes=settings.BRIS_DE_VERRE_DUREE_MINUTES),
        )
        # Tracé SÉPARÉMENT (action dédiée) pour ressortir dans la revue et dans le portail du patient.
        journaliser(self.request, EvenementAudit.Action.BRIS_DE_VERRE, "audit.AccesUrgence", acces.pk, patient.pk,
                    expire_le=acces.expire_le.isoformat())

    @action(detail=True, methods=["post"])
    def reviser(self, request, pk=None):
        acces = get_object_or_404(AccesUrgence, pk=pk)
        entree = RevisionSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        acces.decision = entree.validated_data["decision"]
        acces.commentaire_revision = entree.validated_data.get("commentaire", "")
        acces.revise_par = request.user
        acces.revise_le = timezone.now()
        acces.save()
        journaliser(request, EvenementAudit.Action.MODIFICATION, "audit.AccesUrgence", acces.pk, acces.patient_id,
                    operation="revision", decision=acces.decision)
        return Response(AccesUrgenceSerializer(acces).data)
