from django.utils import timezone
from rest_framework import serializers

from apps.admissions.models import Admission, AffectationLit
from apps.comptes.models import Utilisateur
from apps.etablissement.models import Lit, Service
from apps.patients.models import Patient


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ["id", "code", "nom"]


class LitEtatSerializer(serializers.ModelSerializer):
    """État d'un lit pour le tableau des lits (section 3.2)."""

    service = ServiceSerializer(read_only=True)
    occupe = serializers.SerializerMethodField()
    patient = serializers.SerializerMethodField()
    admission_id = serializers.SerializerMethodField()

    class Meta:
        model = Lit
        fields = ["id", "numero", "service", "en_service", "occupe", "patient", "admission_id"]

    def _active(self, lit):
        # `affectations_actives` est préchargé par la vue (évite N+1 requêtes).
        actives = getattr(lit, "affectations_actives", None)
        return actives[0] if actives else None

    def get_occupe(self, lit):
        return self._active(lit) is not None

    def get_patient(self, lit):
        aff = self._active(lit)
        if not aff:
            return None
        p = aff.admission.patient
        return {"id": str(p.id), "nom": p.nom, "prenom": p.prenom}   # minimisation : rien de clinique

    def get_admission_id(self, lit):
        aff = self._active(lit)
        return str(aff.admission_id) if aff else None


class AffectationSerializer(serializers.ModelSerializer):
    lit = serializers.StringRelatedField()

    class Meta:
        model = AffectationLit
        fields = ["id", "lit", "debut", "fin", "motif_transfert"]


class PatientResumeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ["id", "nom", "prenom", "date_naissance"]


class AdmissionSerializer(serializers.ModelSerializer):
    patient = PatientResumeSerializer(read_only=True)
    affectations = AffectationSerializer(many=True, read_only=True)
    lit_actuel = serializers.SerializerMethodField()

    class Meta:
        model = Admission
        fields = ["id", "patient", "motif", "arrivee_le", "date_conge", "affectations", "lit_actuel"]

    def get_lit_actuel(self, adm):
        aff = next((a for a in adm.affectations.all() if a.fin is None), None)
        return {"id": aff.lit_id, "libelle": str(aff.lit)} if aff else None


class AdmettreSerializer(serializers.Serializer):
    patient = serializers.PrimaryKeyRelatedField(queryset=Patient.objects.all())
    motif = serializers.CharField(max_length=255)
    arrivee_le = serializers.DateTimeField(required=False)
    lit = serializers.IntegerField(required=False)

    def validate_arrivee_le(self, valeur):
        if valeur > timezone.now():
            raise serializers.ValidationError("L'arrivée ne peut pas être dans le futur.")
        return valeur


class TransfererSerializer(serializers.Serializer):
    lit = serializers.IntegerField()
    motif = serializers.CharField(max_length=255, required=False, allow_blank=True)


class AssignerSerializer(serializers.Serializer):
    clinicien = serializers.PrimaryKeyRelatedField(queryset=Utilisateur.objects.filter(is_active=True))
