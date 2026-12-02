"""
Portail patient (section 3.6).

Règle de sécurité centrale : le patient est déterminé par le JETON, jamais
par un paramètre de la requête. Aucune vue n'accepte un « patient_id » :
impossible de demander les données d'un autre patient en changeant un
identifiant dans l'URL (OWASP A01 : IDOR).
"""
import json

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.audit.models import EvenementAudit
from apps.commun.journal import journaliser
from apps.commun.permissions import PermissionMatrice
from apps.dme.models import Allergie, Diagnostic, ResultatExamen
from apps.portail.models import ConsentementEvenement, DemandeDroit, Finalite, etat_consentements
from apps.rendezvous import services as rdv_services
from apps.rendezvous.models import RendezVous
from apps.rendezvous.serializers import DeplacementSerializer, RendezVousSerializer, ReservationSerializer


def patient_connecte(request):
    patient = getattr(request.user, "dossier_patient", None)
    if patient is None:
        raise PermissionDenied("Aucun dossier patient n'est associé à ce compte.")
    return patient


class VuePortail(viewsets.GenericViewSet):
    permission_classes = [PermissionMatrice]

    @property
    def patient(self):
        return patient_connecte(self.request)


def portail(*actions):
    return dict.fromkeys(actions, "portail.patient")


# --- Profil -------------------------------------------------------------------

@api_view(["GET"])
@permission_classes([PermissionMatrice])
def profil(request):
    p = patient_connecte(request)
    return Response({"id": str(p.id), "nom": p.nom, "prenom": p.prenom, "date_naissance": p.date_naissance,
                     "courriel": p.courriel, "telephone": p.telephone, "nam_masque": p.nam_masque})


profil.cls.permissions_par_action = portail("get")


# --- Rendez-vous ----------------------------------------------------------------

class RendezVousPortailVue(mixins.ListModelMixin, VuePortail):
    serializer_class = RendezVousSerializer
    permissions_par_action = portail("list", "create", "annuler", "deplacer")

    def get_queryset(self):
        return RendezVous.objects.filter(patient=self.patient).select_related("medecin", "patient")

    def create(self, request):
        entree = ReservationSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        rdv = rdv_services.reserver(request.user, self.patient, d["medecin"], d["debut"], d["fin"], d["type"])
        journaliser(request, EvenementAudit.Action.CREATION, "rendezvous.RendezVous", rdv.pk, self.patient.pk,
                    canal="portail")
        return Response(RendezVousSerializer(rdv).data, status=201)

    @action(detail=True, methods=["post"])
    def annuler(self, request, pk=None):
        return Response(RendezVousSerializer(rdv_services.annuler(self.get_object())).data)

    @action(detail=True, methods=["post"])
    def deplacer(self, request, pk=None):
        entree = DeplacementSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        return Response(RendezVousSerializer(rdv_services.deplacer(self.get_object(), **entree.validated_data)).data)


# --- Résultats publiés ------------------------------------------------------------

class ResultatPortailSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResultatExamen
        fields = ["id", "type_examen", "valeur", "unite", "valeurs_reference", "interpretation", "preleve_le",
                  "publie_le"]


class ResultatPortailVue(mixins.ListModelMixin, VuePortail):
    serializer_class = ResultatPortailSerializer
    permissions_par_action = portail("list")

    def get_queryset(self):
        # « Publiés » (matrice) : uniquement ce que le médecin a rendu visible.
        return ResultatExamen.objects.filter(patient=self.patient, publie_au_patient=True).order_by("-publie_le")


# --- Consentements ----------------------------------------------------------------

class ConsentementSerializer(serializers.ModelSerializer):
    finalite_libelle = serializers.CharField(source="get_finalite_display", read_only=True)

    class Meta:
        model = ConsentementEvenement
        fields = ["id", "finalite", "finalite_libelle", "accorde", "mode", "version_texte", "cree_le"]
        read_only_fields = ["mode", "version_texte", "cree_le"]


class ConsentementPortailVue(VuePortail):
    permissions_par_action = portail("list", "create")

    def list(self, request):
        etat = etat_consentements(self.patient)
        return Response({
            "etat": [{"finalite": f.value, "libelle": f.label, "accorde": etat[f.value]} for f in Finalite],
            "historique": ConsentementSerializer(
                ConsentementEvenement.objects.filter(patient=self.patient), many=True).data,
        })

    def create(self, request):
        entree = ConsentementSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        evt = entree.save(patient=self.patient, cree_par=request.user, mode=ConsentementEvenement.Mode.PORTAIL)
        journaliser(request, EvenementAudit.Action.MODIFICATION, "portail.Consentement", evt.pk, self.patient.pk,
                    finalite=evt.finalite, accorde=evt.accorde)
        return Response(ConsentementSerializer(evt).data, status=201)


# --- Demandes Loi 25 ------------------------------------------------------------------

class DemandeSerializer(serializers.ModelSerializer):
    jours_restants = serializers.IntegerField(read_only=True)
    en_retard = serializers.BooleanField(read_only=True)
    type_libelle = serializers.CharField(source="get_type_display", read_only=True)

    class Meta:
        model = DemandeDroit
        fields = ["id", "type", "type_libelle", "description", "statut", "cree_le", "echeance", "jours_restants",
                  "en_retard", "traitee_le", "reponse"]
        read_only_fields = ["statut", "echeance", "traitee_le", "reponse"]


class DemandePortailVue(mixins.ListModelMixin, mixins.CreateModelMixin, VuePortail):
    serializer_class = DemandeSerializer
    permissions_par_action = portail("list", "create")

    def get_queryset(self):
        return DemandeDroit.objects.filter(patient=self.patient)

    def perform_create(self, serializer):
        if serializer.validated_data["type"] == DemandeDroit.Type.RECTIFICATION and not \
                serializer.validated_data.get("description", "").strip():
            raise ValidationError({"description": "Précisez le renseignement à corriger."})
        demande = serializer.save(patient=self.patient, cree_par=self.request.user)
        journaliser(self.request, EvenementAudit.Action.CREATION, "portail.DemandeDroit", demande.pk, self.patient.pk)


# --- Accès à mon dossier -----------------------------------------------------------------

ACTIONS_VISIBLES = [EvenementAudit.Action.CONSULTATION, EvenementAudit.Action.MODIFICATION,
                    EvenementAudit.Action.CREATION, EvenementAudit.Action.SIGNATURE,
                    EvenementAudit.Action.BRIS_DE_VERRE, EvenementAudit.Action.EXPORT]


@api_view(["GET"])
@permission_classes([PermissionMatrice])
def acces_a_mon_dossier(request):
    """Qui a consulté mon dossier, et quand (section 3.6). Le patient lui-même est exclu de la liste."""
    p = patient_connecte(request)
    evenements = (EvenementAudit.objects.filter(patient_id=p.pk, action__in=ACTIONS_VISIBLES)
                  .exclude(utilisateur=request.user).select_related("utilisateur")[:200])
    return Response([
        {"horodatage": e.horodatage, "action": e.get_action_display(),
         "personne": (e.utilisateur.get_full_name() or e.utilisateur.username) if e.utilisateur else "Système",
         "roles": e.roles, "urgence": e.action == EvenementAudit.Action.BRIS_DE_VERRE}
        for e in evenements
    ])


acces_a_mon_dossier.cls.permissions_par_action = portail("get")


# --- Portabilité ------------------------------------------------------------------------

@api_view(["GET"])
@permission_classes([PermissionMatrice])
@transaction.atomic
def export_portabilite(request):
    """
    Droit à la portabilité (Loi 25) : export dans un format structuré,
    couramment utilisé (JSON). L'export est enregistré dans le journal
    et comme demande « complétée » pour le suivi.
    """
    p = patient_connecte(request)
    donnees = {
        "format": "hsc-portabilite/1.0",
        "genere_le": timezone.now().isoformat(),
        "identite": {"nom": p.nom, "prenom": p.prenom, "date_naissance": p.date_naissance.isoformat(),
                     "sexe": p.sexe, "nam": p.nam, "courriel": p.courriel, "telephone": p.telephone},
        "allergies": [
            {"substance": a.principe_actif.nom if a.principe_actif else a.substance_libre, "reaction": a.reaction,
             "severite": a.severite} for a in Allergie.objects.filter(patient=p, statut="active")
            .select_related("principe_actif")],
        "diagnostics": [{"libelle": d.libelle, "code_cim10": d.code_cim10, "statut": d.statut,
                         "date": d.cree_le.date().isoformat()}
                        for d in Diagnostic.objects.filter(patient=p).exclude(statut="errone")],
        "resultats": ResultatPortailSerializer(
            ResultatExamen.objects.filter(patient=p, publie_au_patient=True), many=True).data,
        "rendez_vous": [{"debut": r.debut.isoformat(), "type": r.type, "statut": r.statut}
                        for r in RendezVous.objects.filter(patient=p)],
        "consentements": etat_consentements(p),
    }
    DemandeDroit.objects.create(patient=p, cree_par=request.user, type=DemandeDroit.Type.PORTABILITE,
                                statut=DemandeDroit.Statut.COMPLETEE, traitee_le=timezone.now(),
                                reponse="Export automatique généré depuis le portail.")
    journaliser(request, EvenementAudit.Action.EXPORT, "portail.Portabilite", patient_id=p.pk)
    reponse = HttpResponse(json.dumps(donnees, ensure_ascii=False, indent=2, default=str),
                           content_type="application/json; charset=utf-8")
    reponse["Content-Disposition"] = 'attachment; filename="mon-dossier-saint-charles.json"'
    return reponse


export_portabilite.cls.permissions_par_action = portail("get")


# --- Côté personnel : consentements papier et traitement des demandes ----------------------

class ConsentementPersonnelVue(VuePortail):
    """/api/patients/<pk>/consentements/ : lecture (clinique, admission) et saisie papier (admission)."""

    permissions_par_action = {"list": "consentements.lire", "create": "consentements.saisir"}

    def _patient(self):
        from django.shortcuts import get_object_or_404

        from apps.patients.models import Patient

        return get_object_or_404(Patient, pk=self.kwargs["patient_pk"])

    def list(self, request, patient_pk=None):
        patient = self._patient()
        journaliser(request, EvenementAudit.Action.CONSULTATION, "portail.Consentement", patient_id=patient.pk)
        etat = etat_consentements(patient)
        return Response([{"finalite": f.value, "libelle": f.label, "accorde": etat[f.value]} for f in Finalite])

    def create(self, request, patient_pk=None):
        patient = self._patient()
        entree = ConsentementSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        evt = entree.save(patient=patient, cree_par=request.user, mode=ConsentementEvenement.Mode.PAPIER)
        journaliser(request, EvenementAudit.Action.MODIFICATION, "portail.Consentement", evt.pk, patient.pk,
                    finalite=evt.finalite, accorde=evt.accorde, mode="papier")
        return Response(ConsentementSerializer(evt).data, status=201)


class DemandeTraitementSerializer(DemandeSerializer):
    patient_nom = serializers.CharField(source="patient.__str__", read_only=True)

    class Meta(DemandeSerializer.Meta):
        fields = [*DemandeSerializer.Meta.fields, "patient", "patient_nom"]
        read_only_fields = ["type", "description", "echeance", "traitee_le", "patient"]

    def validate(self, d):
        # Même règle que la contrainte `refus_motive`, vérifiée AVANT d'écrire :
        # message clair (400) plutôt qu'une erreur de base de données.
        reponse = d.get("reponse", self.instance.reponse if self.instance else "")
        if d.get("statut") == DemandeDroit.Statut.REFUSEE and not reponse.strip():
            raise serializers.ValidationError({"reponse": "Un refus doit être motivé (Loi 25)."})
        return d


class DemandeTraitementVue(mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Le RPRP traite les demandes et suit le délai de 30 jours."""

    serializer_class = DemandeTraitementSerializer
    http_method_names = ["get", "patch", "head", "options"]
    permissions_par_action = {"list": "demandes.traiter", "partial_update": "demandes.traiter"}

    def get_queryset(self):
        qs = DemandeDroit.objects.select_related("patient")
        if self.request.query_params.get("ouvertes") == "1":
            qs = qs.filter(statut__in=[DemandeDroit.Statut.RECUE, DemandeDroit.Statut.EN_TRAITEMENT])
        return qs

    def perform_update(self, serializer):
        statut = serializer.validated_data.get("statut")
        termine = statut in (DemandeDroit.Statut.COMPLETEE, DemandeDroit.Statut.REFUSEE)
        demande = serializer.save(
            traitee_par=self.request.user if termine else serializer.instance.traitee_par,
            traitee_le=timezone.now() if termine else serializer.instance.traitee_le,
        )
        journaliser(self.request, EvenementAudit.Action.MODIFICATION, "portail.DemandeDroit", demande.pk,
                    demande.patient_id, statut=demande.statut)
