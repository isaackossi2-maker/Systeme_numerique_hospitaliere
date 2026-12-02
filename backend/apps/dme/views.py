"""
API du DME : /api/patients/<patient_pk>/<ressource>/

Toutes ces vues héritent de VueElementDossier : rôle + lien de soins +
journal de consultation + historisation des modifications, sans rien
réécrire ici. Chaque vue ne déclare que SES permissions.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import EvenementAudit, Historique
from apps.commun.journal import journaliser
from apps.commun.vues import VueElementDossier
from apps.dme import services
from apps.dme.models import NoteClinique
from apps.dme.serializers import (
    AddendaSerializer,
    AdministrationSerializer,
    AllergieSerializer,
    AntecedentSerializer,
    DiagnosticSerializer,
    NoteCliniqueSerializer,
    PrescriptionSerializer,
    ResultatExamenSerializer,
    SigneVitalSerializer,
    SoinInfirmierSerializer,
)


def permissions(lire, ecrire):
    return {"list": lire, "retrieve": lire, "create": ecrire, "partial_update": ecrire}


class AntecedentVue(VueElementDossier):
    serializer_class = AntecedentSerializer
    ressource_audit = "dme.Antecedent"
    permissions_par_action = permissions("antecedents.lire", "antecedents.ecrire")


class AllergieVue(VueElementDossier):
    serializer_class = AllergieSerializer
    ressource_audit = "dme.Allergie"
    permissions_par_action = permissions("allergies.lire", "allergies.ecrire")


class DiagnosticVue(VueElementDossier):
    serializer_class = DiagnosticSerializer
    ressource_audit = "dme.Diagnostic"
    permissions_par_action = permissions("diagnostics.lire", "diagnostics.ecrire")


class SigneVitalVue(VueElementDossier):
    serializer_class = SigneVitalSerializer
    ressource_audit = "dme.SigneVital"
    permissions_par_action = permissions("soins.lire", "soins.ecrire")
    http_method_names = ["get", "post", "head", "options"]   # une mesure ne se modifie pas


class SoinInfirmierVue(VueElementDossier):
    serializer_class = SoinInfirmierSerializer
    ressource_audit = "dme.SoinInfirmier"
    permissions_par_action = permissions("soins.lire", "soins.ecrire")


class NoteCliniqueVue(VueElementDossier):
    serializer_class = NoteCliniqueSerializer
    ressource_audit = "dme.NoteClinique"
    permissions_par_action = {
        **permissions("notes.lire", "notes.ecrire"),
        "signer": "notes.ecrire",
        "addenda": "notes.ecrire",
        "historique": "notes.lire",
    }

    def get_queryset(self):
        # Les addenda s'affichent sous leur note, pas dans la liste principale.
        qs = super().get_queryset().select_related("cree_par", "signee_par")
        return qs.filter(note_parente__isnull=True) if self.action == "list" else qs

    def perform_update(self, serializer):
        note = serializer.instance
        if note.statut == NoteClinique.Statut.SIGNEE:
            raise ValidationError("Une note signée ne peut pas être modifiée : ajoutez un addenda.")
        if note.cree_par_id != self.request.user.pk:
            raise ValidationError("Seul l'auteur peut modifier son brouillon.")
        super().perform_update(serializer)

    @action(detail=True, methods=["post"])
    def signer(self, request, patient_pk=None, pk=None):
        note = services.signer_note(request.user, self.get_object())
        journaliser(request, EvenementAudit.Action.SIGNATURE, self.ressource_audit, note.pk, self.patient.pk)
        return Response(NoteCliniqueSerializer(note).data)

    @action(detail=True, methods=["post"])
    def addenda(self, request, patient_pk=None, pk=None):
        entree = AddendaSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        addenda = services.creer_addenda(request.user, self.get_object(), entree.validated_data["contenu"])
        journaliser(request, EvenementAudit.Action.CREATION, self.ressource_audit, addenda.pk, self.patient.pk,
                    addenda_de=str(addenda.note_parente_id))
        return Response(NoteCliniqueSerializer(addenda).data, status=201)

    @action(detail=True, methods=["get"])
    def historique(self, request, patient_pk=None, pk=None):
        """Critère 3.3 : l'historique complet d'une note (versions du brouillon + addenda)."""
        note = self.get_object()
        versions = Historique.objects.filter(ressource_type="dme.NoteClinique", ressource_id=str(note.pk))
        return Response({
            "note": NoteCliniqueSerializer(note).data,
            "modifications": [
                {"horodatage": h.horodatage, "auteur": h.auteur.get_full_name() or h.auteur.username,
                 "changements": h.changements}
                for h in versions.select_related("auteur")
            ],
            "addenda": NoteCliniqueSerializer(note.addenda.order_by("cree_le"), many=True).data,
        })


class PrescriptionVue(VueElementDossier):
    serializer_class = PrescriptionSerializer
    ressource_audit = "dme.Prescription"
    permissions_par_action = {
        **permissions("prescriptions.lire", "prescriptions.ecrire"),
        "verifier": "prescriptions.ecrire",
        "administrer": "administrations.ecrire",
        "administrations": "prescriptions.lire",
    }

    def get_queryset(self):
        return super().get_queryset().select_related("medicament", "cree_par")

    def perform_create(self, serializer):
        d = serializer.validated_data
        conflits = services.verifier_prescription(
            self.patient, d["medicament"], d.get("alerte_allergie_ignoree", False),
            d.get("justification_derogation", ""),
        )
        if not conflits:
            serializer.validated_data["alerte_allergie_ignoree"] = False
            serializer.validated_data["justification_derogation"] = ""
        super().perform_create(serializer)
        if conflits:
            journaliser(self.request, EvenementAudit.Action.CREATION, self.ressource_audit, serializer.instance.pk,
                        self.patient.pk, derogation_allergie=True)

    @action(detail=False, methods=["post"])
    def verifier(self, request, patient_pk=None):
        """Vérifie un médicament AVANT de prescrire (le front affiche l'alerte tôt)."""
        from django.shortcuts import get_object_or_404

        from apps.referentiel.models import Medicament

        medicament = get_object_or_404(Medicament, pk=request.data.get("medicament"))
        return Response({"allergies": services.allergies_en_conflit(self.patient, medicament)})

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def administrer(self, request, patient_pk=None, pk=None):
        entree = AdministrationSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        administration = services.administrer(request.user, self.get_object(), d["quantite"], d["statut"],
                                              d.get("remarque", ""))
        journaliser(request, EvenementAudit.Action.CREATION, "dme.AdministrationMedicament", administration.pk,
                    self.patient.pk)
        return Response(AdministrationSerializer(administration).data, status=201)

    @action(detail=True, methods=["get"])
    def administrations(self, request, patient_pk=None, pk=None):
        prescription = self.get_object()
        return Response(AdministrationSerializer(prescription.administrations.order_by("-administree_le"),
                                                 many=True).data)


class ResultatExamenVue(VueElementDossier):
    serializer_class = ResultatExamenSerializer
    ressource_audit = "dme.ResultatExamen"
    permissions_par_action = {**permissions("resultats.lire", "resultats.ecrire"), "publier": "resultats.ecrire"}

    @action(detail=True, methods=["post"])
    def publier(self, request, patient_pk=None, pk=None):
        """Rend le résultat visible dans le portail (confidentialité par défaut : jamais automatique)."""
        resultat = self.get_object()
        if not resultat.publie_au_patient:
            resultat.publie_au_patient = True
            resultat.publie_le = timezone.now()
            resultat.publie_par = request.user
            resultat.save()
            journaliser(request, EvenementAudit.Action.MODIFICATION, self.ressource_audit, resultat.pk,
                        self.patient.pk, operation="publication_patient")
        return Response(ResultatExamenSerializer(resultat).data)
