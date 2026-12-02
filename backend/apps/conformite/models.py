"""
Conformité Loi 25 : registre des incidents et politique de conservation (section 5.3).
"""
from django.db import models
from django.db.models import Q

from apps.commun.modeles import ModeleClinique, ModeleHorodate


class IncidentConfidentialite(ModeleClinique):
    """
    Registre des incidents de confidentialité (Loi 25, art. 3.8).
    TOUT incident est consigné. S'il présente un « risque de préjudice
    sérieux », il faut aviser la Commission d'accès à l'information (CAI) et
    les personnes concernées avec diligence.
    """

    detecte_le = models.DateTimeField()
    description = models.TextField()
    renseignements_vises = models.TextField()      # quelles catégories de données
    nb_personnes_visees = models.PositiveIntegerField(default=0)
    risque_prejudice_serieux = models.BooleanField()
    mesures_prises = models.TextField(blank=True)
    cai_avisee_le = models.DateTimeField(null=True, blank=True)
    personnes_avisees_le = models.DateTimeField(null=True, blank=True)
    clos_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-detecte_le"]
        constraints = [
            # On ne ferme pas un incident grave sans avoir avisé la CAI ET les personnes.
            models.CheckConstraint(
                condition=(
                    Q(clos_le__isnull=True) | Q(risque_prejudice_serieux=False)
                    | Q(cai_avisee_le__isnull=False, personnes_avisees_le__isnull=False)
                ),
                name="incident_grave_avise_avant_cloture",
            ),
        ]


class PolitiqueConservation(ModeleHorodate):
    """Durée de conservation configurable PAR TYPE de donnée."""

    class TypeDonnee(models.TextChoices):
        DOSSIER_CLINIQUE = "dossier_clinique", "Dossier clinique (après le dernier épisode de soins)"
        JOURNAL_AUDIT = "journal_audit", "Journal d'audit"
        RENDEZ_VOUS = "rendez_vous", "Rendez-vous"
        DEMANDE_DROIT = "demande_droit", "Demandes Loi 25"
        MOUVEMENT_STOCK = "mouvement_stock", "Mouvements de stock (aucune donnée personnelle)"

    class Action(models.TextChoices):
        DESTRUCTION = "destruction", "Destruction"
        ANONYMISATION = "anonymisation", "Anonymisation"

    type_donnee = models.CharField(max_length=30, choices=TypeDonnee.choices, unique=True)
    duree_annees = models.PositiveSmallIntegerField()
    action = models.CharField(max_length=15, choices=Action.choices)
    justification = models.TextField()   # référence légale ou administrative
