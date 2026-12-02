"""
Structure physique de l'hôpital : services (unités de soins) et lits.

Remarque importante : un lit n'a PAS de champ « occupe ».
L'occupation se DÉDUIT des affectations de lit actives (app admissions).
Une seule source de vérité => impossible d'avoir un booléen désynchronisé.
"""
from django.db import models


class Service(models.Model):
    """Unité de soins : urgence, médecine interne, chirurgie, pédiatrie..."""

    code = models.SlugField(max_length=20, unique=True)   # ex. « MED-INT »
    nom = models.CharField(max_length=100)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom


class Lit(models.Model):
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="lits")
    numero = models.CharField(max_length=10)               # ex. « 3-12A »
    # Un lit peut être temporairement hors service (bris, désinfection).
    # Le taux d'occupation se calcule sur les lits « en_service ».
    en_service = models.BooleanField(default=True)

    class Meta:
        ordering = ["service", "numero"]
        constraints = [
            # Le même numéro ne peut exister deux fois dans un service.
            models.UniqueConstraint(fields=["service", "numero"], name="lit_numero_unique_par_service"),
        ]

    def __str__(self):
        return f"{self.service.code} · lit {self.numero}"
