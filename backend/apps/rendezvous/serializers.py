from rest_framework import serializers

from apps.comptes.models import Role, Utilisateur
from apps.patients.models import Patient
from apps.rendezvous.models import PlageDisponibilite, RendezVous

MEDECINS = Utilisateur.objects.filter(groups__name=Role.MEDECIN.value, is_active=True)


class RendezVousSerializer(serializers.ModelSerializer):
    medecin_nom = serializers.SerializerMethodField()
    patient_nom = serializers.SerializerMethodField()
    teleconsultation = serializers.SerializerMethodField()

    class Meta:
        model = RendezVous
        fields = ["id", "patient", "patient_nom", "medecin", "medecin_nom", "debut", "fin", "type", "statut",
                  "motif", "teleconsultation"]
        read_only_fields = ["statut"]

    def get_medecin_nom(self, r):
        return r.medecin.get_full_name() or r.medecin.username

    def get_patient_nom(self, r):
        return f"{r.patient.prenom} {r.patient.nom}"

    def get_teleconsultation(self, r):
        # Le chemin contient le jeton ; il ne mène à la salle que dans la fenêtre de validité.
        return f"/teleconsultation/{r.jeton_teleconsultation}" if r.jeton_teleconsultation else None


class ReservationSerializer(serializers.Serializer):
    patient = serializers.PrimaryKeyRelatedField(queryset=Patient.objects.all(), required=False)
    medecin = serializers.PrimaryKeyRelatedField(queryset=MEDECINS)
    debut = serializers.DateTimeField()
    fin = serializers.DateTimeField()
    type = serializers.ChoiceField(choices=RendezVous.Type.choices, default=RendezVous.Type.PRESENTIEL)
    motif = serializers.CharField(max_length=255, required=False, allow_blank=True)

    def validate(self, d):
        if d["fin"] <= d["debut"]:
            raise serializers.ValidationError("La fin doit suivre le début.")
        return d


class DeplacementSerializer(serializers.Serializer):
    debut = serializers.DateTimeField()
    fin = serializers.DateTimeField()


class PlageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlageDisponibilite
        fields = ["id", "debut", "fin", "duree_rdv_minutes", "virtuel_permis"]

    def validate(self, d):
        if d["fin"] <= d["debut"]:
            raise serializers.ValidationError("La fin doit suivre le début.")
        if not 10 <= d.get("duree_rdv_minutes", 30) <= 120:
            raise serializers.ValidationError("Durée de rendez-vous entre 10 et 120 minutes.")
        return d
