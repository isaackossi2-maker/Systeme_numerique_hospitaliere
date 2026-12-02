from rest_framework import serializers

from apps.dme.models import (
    AdministrationMedicament,
    Allergie,
    Antecedent,
    Diagnostic,
    NoteClinique,
    Prescription,
    ResultatExamen,
    SigneVital,
    SoinInfirmier,
)
from apps.referentiel.models import Medicament


class AuteurField(serializers.Field):
    """Affiche « Prénom Nom » de l'auteur, en lecture seule."""

    def __init__(self, **kwargs):
        kwargs["read_only"] = True
        super().__init__(**kwargs)

    def to_representation(self, utilisateur):
        return utilisateur.get_full_name() or utilisateur.username if utilisateur else None


CHAMPS_COMMUNS = ["id", "cree_le", "cree_par_id", "cree_par_nom"]


class BaseDossierSerializer(serializers.ModelSerializer):
    cree_par_id = serializers.IntegerField(read_only=True)
    cree_par_nom = AuteurField(source="cree_par")


class AntecedentSerializer(BaseDossierSerializer):
    class Meta:
        model = Antecedent
        fields = [*CHAMPS_COMMUNS, "type", "description", "date_debut"]


class AllergieSerializer(BaseDossierSerializer):
    principe_actif_nom = serializers.CharField(source="principe_actif.nom", read_only=True, default=None)

    class Meta:
        model = Allergie
        fields = [*CHAMPS_COMMUNS, "principe_actif", "principe_actif_nom", "substance_libre", "reaction",
                  "severite", "statut"]

    def validate(self, data):
        principe = data.get("principe_actif", getattr(self.instance, "principe_actif", None))
        libre = data.get("substance_libre", getattr(self.instance, "substance_libre", ""))
        if not principe and not libre:
            raise serializers.ValidationError("Indiquez un principe actif ou une substance.")
        return data


class DiagnosticSerializer(BaseDossierSerializer):
    class Meta:
        model = Diagnostic
        fields = [*CHAMPS_COMMUNS, "code_cim10", "libelle", "statut"]


class NoteCliniqueSerializer(BaseDossierSerializer):
    signee_par_nom = AuteurField(source="signee_par")
    nb_addenda = serializers.IntegerField(source="addenda.count", read_only=True)

    class Meta:
        model = NoteClinique
        fields = [*CHAMPS_COMMUNS, "modifie_le", "type", "contenu", "statut", "signee_le", "signee_par_nom",
                  "note_parente", "nb_addenda"]
        read_only_fields = ["statut", "signee_le", "note_parente"]

    def validate_type(self, valeur):
        if valeur == NoteClinique.Type.ADDENDA:
            raise serializers.ValidationError("Utilisez l'action « addenda » d'une note signée.")
        return valeur


class AddendaSerializer(serializers.Serializer):
    contenu = serializers.CharField()


class SigneVitalSerializer(BaseDossierSerializer):
    class Meta:
        model = SigneVital
        fields = [*CHAMPS_COMMUNS, "mesure_le", "temperature_c", "frequence_cardiaque", "frequence_respiratoire",
                  "tension_systolique", "tension_diastolique", "saturation_o2", "douleur"]

    def validate(self, data):
        mesures = [k for k in self.Meta.fields if k not in (*CHAMPS_COMMUNS, "mesure_le")]
        if not any(data.get(k) is not None for k in mesures):
            raise serializers.ValidationError("Saisissez au moins une mesure.")
        return data


class SoinInfirmierSerializer(BaseDossierSerializer):
    class Meta:
        model = SoinInfirmier
        fields = [*CHAMPS_COMMUNS, "realise_le", "description"]


class PrescriptionSerializer(BaseDossierSerializer):
    medicament = serializers.PrimaryKeyRelatedField(queryset=Medicament.objects.filter(actif=True))
    medicament_libelle = serializers.CharField(source="medicament.__str__", read_only=True)

    class Meta:
        model = Prescription
        fields = [*CHAMPS_COMMUNS, "medicament", "medicament_libelle", "dose", "voie", "frequence", "debut", "fin",
                  "statut", "alerte_allergie_ignoree", "justification_derogation"]


class AdministrationSerializer(serializers.ModelSerializer):
    cree_par_nom = AuteurField(source="cree_par")

    class Meta:
        model = AdministrationMedicament
        fields = ["id", "prescription", "administree_le", "quantite", "statut", "remarque", "cree_par_nom"]
        read_only_fields = ["prescription", "administree_le"]

    def validate_quantite(self, valeur):
        if valeur <= 0 or valeur > 100:
            raise serializers.ValidationError("Quantité invalide.")
        return valeur


class ResultatExamenSerializer(BaseDossierSerializer):
    publie_par_nom = AuteurField(source="publie_par")

    class Meta:
        model = ResultatExamen
        fields = [*CHAMPS_COMMUNS, "type_examen", "valeur", "unite", "valeurs_reference", "interpretation",
                  "preleve_le", "publie_au_patient", "publie_le", "publie_par_nom"]
        read_only_fields = ["publie_au_patient", "publie_le"]
