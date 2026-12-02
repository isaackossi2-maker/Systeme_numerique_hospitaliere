from datetime import date

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.audit.models import EvenementAudit
from apps.commun.journal import journaliser
from apps.commun.permissions import EstAuthentifie, PermissionMatrice
from apps.comptes.models import Role, Utilisateur
from apps.rendezvous import services
from apps.rendezvous.models import PlageDisponibilite, RendezVous
from apps.rendezvous.serializers import (
    DeplacementSerializer,
    PlageSerializer,
    RendezVousSerializer,
    ReservationSerializer,
)


class RendezVousVue(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Rendez-vous côté personnel (admission, médecin). Les patients passent par le portail."""

    serializer_class = RendezVousSerializer
    permissions_par_action = {
        "list": "rendezvous.lire", "retrieve": "rendezvous.lire", "create": "rendezvous.gerer",
        "annuler": "rendezvous.gerer", "deplacer": "rendezvous.gerer", "terminer": "rendezvous.gerer",
    }

    def get_queryset(self):
        qs = RendezVous.objects.select_related("patient", "medecin")
        p = self.request.query_params
        # Un médecin voit SON calendrier par défaut.
        if Role.MEDECIN.value in self.request.user.roles and Role.ADMISSION.value not in self.request.user.roles:
            qs = qs.filter(medecin=self.request.user)
        elif m := p.get("medecin"):
            qs = qs.filter(medecin_id=m)
        if d := p.get("date"):
            qs = qs.filter(debut__date=d)
        if p.get("a_venir") == "1":
            qs = qs.filter(fin__gte=timezone.now())
        return qs

    def create(self, request):
        entree = ReservationSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        if "patient" not in d:
            raise ValidationError({"patient": "Champ obligatoire."})
        rdv = services.reserver(request.user, d["patient"], d["medecin"], d["debut"], d["fin"], d["type"],
                                d.get("motif", ""))
        journaliser(request, EvenementAudit.Action.CREATION, "rendezvous.RendezVous", rdv.pk, rdv.patient_id)
        return Response(RendezVousSerializer(rdv).data, status=201)

    @action(detail=True, methods=["post"])
    def annuler(self, request, pk=None):
        return Response(RendezVousSerializer(services.annuler(self.get_object())).data)

    @action(detail=True, methods=["post"])
    def deplacer(self, request, pk=None):
        entree = DeplacementSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        rdv = services.deplacer(self.get_object(), **entree.validated_data)
        return Response(RendezVousSerializer(rdv).data)

    @action(detail=True, methods=["post"])
    def terminer(self, request, pk=None):
        rdv = self.get_object()
        rdv.statut = request.data.get("statut", RendezVous.Statut.TERMINE)
        if rdv.statut not in (RendezVous.Statut.TERMINE, RendezVous.Statut.ABSENT):
            raise ValidationError("Statut invalide.")
        rdv.save()
        return Response(RendezVousSerializer(rdv).data)


class PlageVue(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Le médecin gère SES plages de disponibilité."""

    serializer_class = PlageSerializer
    permissions_par_action = {"list": "rendezvous.gerer", "create": "rendezvous.gerer",
                              "destroy": "rendezvous.gerer"}

    def get_queryset(self):
        return PlageDisponibilite.objects.filter(medecin=self.request.user, fin__gte=timezone.now())

    def perform_create(self, serializer):
        if Role.MEDECIN.value not in self.request.user.roles:
            raise PermissionDenied("Seul un médecin définit ses disponibilités.")
        serializer.save(medecin=self.request.user)

    def perform_destroy(self, instance):
        if RendezVous.objects.filter(medecin=instance.medecin, debut__gte=instance.debut, fin__lte=instance.fin,
                                     statut=RendezVous.Statut.PLANIFIE).exists():
            raise ValidationError("Des rendez-vous sont planifiés sur cette plage : annulez-les d'abord.")
        instance.delete()


@api_view(["GET"])
@permission_classes([PermissionMatrice])
def creneaux(request):
    medecin = get_object_or_404(Utilisateur, pk=request.query_params.get("medecin"), groups__name=Role.MEDECIN.value)
    try:
        jour = date.fromisoformat(request.query_params.get("date", ""))
    except ValueError as exc:
        raise ValidationError({"date": "Format AAAA-MM-JJ attendu."}) from exc
    return Response(services.creneaux_libres(medecin, jour))


creneaux.cls.permissions_par_action = {"get": ("rendezvous.lire", "portail.patient")}


@api_view(["GET"])
@permission_classes([EstAuthentifie])
def teleconsultation(request, jeton):
    """
    Lien unique et à durée limitée (section 3.4). Seuls le patient concerné
    et son médecin obtiennent l'adresse de la salle, et seulement dans la
    fenêtre de validité.
    """
    rdv = RendezVous.objects.filter(jeton_teleconsultation=jeton).select_related("patient", "medecin").first()
    if rdv is None:
        raise NotFound("Lien de téléconsultation invalide.")
    est_patient = getattr(request.user, "dossier_patient", None) == rdv.patient
    if not (est_patient or request.user == rdv.medecin):
        journaliser(request, EvenementAudit.Action.ACCES_REFUSE, "rendezvous.Teleconsultation", rdv.pk, rdv.patient_id)
        request.acces_refuse_journalise = True
        raise PermissionDenied("Ce lien ne vous est pas destiné.")
    if not rdv.lien_valide_a(timezone.now()):
        return Response({"valide": False, "debut": rdv.debut, "fin": rdv.fin,
                         "detail": "Le lien est actif de 15 minutes avant à 30 minutes après le rendez-vous."})
    journaliser(request, EvenementAudit.Action.CONSULTATION, "rendezvous.Teleconsultation", rdv.pk, rdv.patient_id)
    return Response({"valide": True, "url": f"{settings.JITSI_URL.rstrip('/')}/{rdv.salle_jitsi}"})
