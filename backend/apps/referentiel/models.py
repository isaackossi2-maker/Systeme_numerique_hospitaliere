"""
Référentiel partagé : principes actifs et médicaments.

Pourquoi une app séparée ? Le DME (prescriptions, allergies) ET les stocks
ont besoin du catalogue des médicaments. Si on le mettait dans `dme`, les
stocks dépendraient du DME (et inversement pour la sortie de stock) : une
dépendance circulaire. Un référentiel commun casse ce cycle :

    referentiel  <--  dme  <--  stocks
"""
from django.db import models


class PrincipeActif(models.Model):
    """
    Molécule : amoxicilline, ibuprofène...
    C'est à ce niveau qu'on détecte les conflits avec une allergie : un patient
    allergique à la pénicilline l'est quel que soit le nom commercial.
    """

    nom = models.CharField(max_length=150, unique=True)
    # Classe thérapeutique, pour les allergies croisées (ex. « pénicillines »).
    classe = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom


class Medicament(models.Model):
    """Produit tel qu'on le prescrit et le stocke : « Amoxicilline 500 mg capsule »."""

    nom = models.CharField(max_length=200)
    # DIN : numéro d'identification du médicament attribué par Santé Canada.
    din = models.CharField(max_length=8, unique=True, null=True, blank=True)
    forme = models.CharField(max_length=50)        # comprimé, capsule, injectable...
    dosage = models.CharField(max_length=50)       # « 500 mg », « 10 mg/mL »
    principes_actifs = models.ManyToManyField(PrincipeActif, related_name="medicaments")
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return f"{self.nom} {self.dosage} ({self.forme})"
