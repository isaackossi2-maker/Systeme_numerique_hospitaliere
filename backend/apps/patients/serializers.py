import re
from datetime import date

from rest_framework import serializers

from apps.patients.models import Patient

# Format du NAM québécois : 4 lettres + 8 chiffres (ex. TREM 8001 0112).
# Les NAM des données de démonstration commencent par « FICT » ou sont générés.
NAM_REGEX = re.compile(r"^[A-Z]{4}\d{8}$")


class PatientSerializer(serializers.ModelSerializer):
    # Le NAM complet est accepté en écriture mais JAMAIS renvoyé : on renvoie
    # une version masquée (minimisation de l'exposition).
    nam = serializers.CharField(write_only=True)
    nam_masque = serializers.CharField(read_only=True)
    confirmer_doublon = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Patient
        fields = [
            "id", "nom", "prenom", "date_naissance", "sexe", "nam", "nam_masque",
            "courriel", "telephone", "confirmer_doublon", "cree_le",
        ]
        read_only_fields = ["id", "cree_le"]

    def validate_nam(self, valeur):
        valeur = "".join(valeur.split()).upper()
        if not NAM_REGEX.match(valeur):
            raise serializers.ValidationError("Format attendu : 4 lettres suivies de 8 chiffres.")
        return valeur

    def validate_date_naissance(self, valeur):
        if valeur > date.today():
            raise serializers.ValidationError("La date de naissance ne peut pas être dans le futur.")
        return valeur

    def validate_nom(self, valeur):
        return valeur.strip()

    def validate_prenom(self, valeur):
        return valeur.strip()


class PatientRechercheSerializer(serializers.ModelSerializer):
    """Résultat de recherche : le strict minimum pour identifier la bonne personne."""

    class Meta:
        model = Patient
        fields = ["id", "nom", "prenom", "date_naissance", "sexe"]
