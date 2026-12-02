from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from apps.audit.models import EvenementAudit
from apps.commun.journal import journaliser
from apps.commun.permissions import MATRICE, EstAuthentifie, a_permission
from apps.comptes import services
from apps.comptes.models import ROLES_PERSONNEL, Role, Utilisateur
from apps.etablissement.models import Service


@api_view(["GET"])
@permission_classes([EstAuthentifie])
def moi(request):
    """Qui suis-je ? Le front s'en sert pour afficher le bon menu (sans jamais s'y fier pour la sécurité)."""
    u = request.user
    from apps.patients.models import Patient

    return Response({
        "id": u.pk,
        "nom_utilisateur": u.username,
        "nom": u.get_full_name(),
        "roles": sorted(u.roles),
        "service": {"id": u.service.pk, "nom": u.service.nom} if u.service else None,
        "permissions": sorted(p for p in MATRICE if a_permission(u, p)),
        # Compte créé sur la page d'inscription mais pas encore relié à un dossier.
        "inscription_a_finaliser": not (u.roles - {Role.PATIENT.value})
                                   and not Patient.objects.filter(compte=u).exists(),
    })


class CompteSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    service = serializers.CharField(source="service.nom", default=None)
    service_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Utilisateur
        fields = ["id", "username", "first_name", "last_name", "email", "is_active", "roles", "service",
                  "service_id", "last_login"]

    def get_roles(self, u):
        return sorted(g.name for g in u.groups.all())


CHOIX_ROLES_PERSONNEL = sorted(ROLES_PERSONNEL)


class InvitationSerializer(serializers.Serializer):
    username = serializers.RegexField(r"^[a-z0-9][a-z0-9._-]{2,49}$", error_messages={
        "invalid": "3 à 50 caractères : lettres minuscules, chiffres, point, tiret."})
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    roles = serializers.ListField(child=serializers.ChoiceField(choices=CHOIX_ROLES_PERSONNEL), min_length=1)
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.filter(actif=True), required=False,
                                                 allow_null=True)


class ModificationSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150, required=False)
    last_name = serializers.CharField(max_length=150, required=False)
    roles = serializers.ListField(child=serializers.ChoiceField(choices=CHOIX_ROLES_PERSONNEL), min_length=1,
                                  required=False)
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.filter(actif=True), required=False,
                                                 allow_null=True)


class CompteVue(mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    Gestion des comptes par l'ADMINISTRATEUR SYSTÈME (rôle admin_ti) : inviter le
    personnel, changer ses rôles et son service, désactiver, renvoyer l'invitation,
    réinitialiser la 2FA. Les changements sont faits dans Keycloak, puis localement.
    """

    serializer_class = CompteSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permissions_par_action = {
        "list": "comptes.gerer", "create": "comptes.gerer", "partial_update": "comptes.gerer",
        "desactiver": "comptes.gerer", "reactiver": "comptes.gerer",
        "renvoyer_invitation": "comptes.gerer", "reinitialiser_2fa": "comptes.gerer",
        "cliniciens": ("admissions.gerer", "rendezvous.lire", "portail.patient"),
    }

    def get_queryset(self):
        qs = Utilisateur.objects.prefetch_related("groups").select_related("service").order_by("username")
        if self.request.query_params.get("type") == "personnel":
            qs = qs.exclude(groups__name=Role.PATIENT.value)
        elif self.request.query_params.get("type") == "patients":
            qs = qs.filter(groups__name=Role.PATIENT.value)
        if q := self.request.query_params.get("q"):
            qs = qs.filter(username__icontains=q) | qs.filter(last_name__icontains=q)
        return qs

    def _journal(self, compte, operation, **details):
        journaliser(self.request, EvenementAudit.Action.MODIFICATION if operation != "invitation"
                    else EvenementAudit.Action.CREATION, "comptes.Utilisateur", compte.pk,
                    operation=operation, **details)

    def create(self, request):
        """Invite un membre du personnel : compte créé dans Keycloak + courriel d'invitation."""
        entree = InvitationSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        compte = services.inviter(request.user, d["username"], d["email"], d["first_name"], d["last_name"],
                                  d["roles"], d.get("service"))
        self._journal(compte, "invitation", roles=sorted(d["roles"]))
        return Response(CompteSerializer(compte).data, status=201)

    def partial_update(self, request, pk=None):
        compte = self.get_object()
        entree = ModificationSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        avant = sorted(compte.roles)
        compte = services.modifier(request.user, compte, roles=d.get("roles"), service=d.get("service"),
                                   changer_service="service" in d, prenom=d.get("first_name"),
                                   nom=d.get("last_name"))
        self._journal(compte, "modification", roles_avant=avant, roles_apres=sorted(compte.roles))
        return Response(CompteSerializer(compte).data)

    @action(detail=True, methods=["post"])
    def desactiver(self, request, pk=None):
        compte = services.definir_actif(request.user, self.get_object(), False)
        self._journal(compte, "desactivation")
        return Response(CompteSerializer(compte).data)

    @action(detail=True, methods=["post"])
    def reactiver(self, request, pk=None):
        compte = services.definir_actif(request.user, self.get_object(), True)
        self._journal(compte, "reactivation")
        return Response(CompteSerializer(compte).data)

    @action(detail=True, methods=["post"], url_path="renvoyer-invitation")
    def renvoyer_invitation(self, request, pk=None):
        compte = self.get_object()
        services.renvoyer_invitation(request.user, compte)
        self._journal(compte, "renvoi_invitation")
        return Response({"detail": "Invitation renvoyée."})

    @action(detail=True, methods=["post"], url_path="reinitialiser-2fa")
    def reinitialiser_2fa(self, request, pk=None):
        compte = self.get_object()
        nombre = services.reinitialiser_2fa(request.user, compte)
        self._journal(compte, "reinitialisation_2fa")
        return Response({"detail": "2FA réinitialisée.", "appareils_retires": nombre})

    @action(detail=False, methods=["get"])
    def cliniciens(self, request):
        """Liste minimale des médecins (et infirmiers) : pour les rendez-vous et les assignations."""
        role = request.query_params.get("role", Role.MEDECIN.value)
        if role not in (Role.MEDECIN.value, Role.INFIRMIER.value):
            role = Role.MEDECIN.value
        qs = Utilisateur.objects.filter(is_active=True, groups__name=role).select_related("service")
        return Response([
            {"id": u.pk, "nom": u.get_full_name() or u.username, "service": u.service.nom if u.service else None}
            for u in qs.order_by("last_name")
        ])
