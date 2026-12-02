"""
Admissions, attribution des lits et équipe de soins.

Différence avec la version vue en cours de discussion : un patient peut être
TRANSFÉRÉ d'un lit à un autre pendant son séjour. On sépare donc :

    Admission       = le séjour complet (arrivée -> congé)
    AffectationLit  = une période dans UN lit (un séjour peut en avoir plusieurs)

La règle « un lit ne peut jamais être attribué à deux patients » est
garantie PAR LA BASE DE DONNÉES (contraintes uniques partielles), pas
seulement par le code.
"""
from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.commun.modeles import ModeleClinique


class Admission(ModeleClinique):
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="admissions")
    motif = models.CharField(max_length=255)

    # Indicateur SMART « délai d'admission » = première affectation de lit - arrivée.
    # On stocke l'arrivée explicitement : elle précède la saisie dans le système.
    arrivee_le = models.DateTimeField()

    date_conge = models.DateTimeField(null=True, blank=True)
    conge_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="+",
    )

    class Meta:
        ordering = ["-arrivee_le"]
        constraints = [
            # Un patient n'a qu'UNE admission en cours à la fois.
            models.UniqueConstraint(
                fields=["patient"],
                condition=Q(date_conge__isnull=True),
                name="une_admission_active_par_patient",
            ),
            models.CheckConstraint(
                condition=Q(date_conge__isnull=True) | Q(date_conge__gte=F("arrivee_le")),
                name="admission_conge_apres_arrivee",
            ),
        ]

    @property
    def en_cours(self) -> bool:
        return self.date_conge is None

    def __str__(self):
        return f"Admission de {self.patient} ({self.arrivee_le:%Y-%m-%d})"


class AffectationLit(ModeleClinique):
    """Une période passée dans un lit. `fin` vide = le patient y est actuellement."""

    admission = models.ForeignKey(Admission, on_delete=models.PROTECT, related_name="affectations")
    lit = models.ForeignKey("etablissement.Lit", on_delete=models.PROTECT, related_name="affectations")
    debut = models.DateTimeField()
    fin = models.DateTimeField(null=True, blank=True)
    motif_transfert = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-debut"]
        constraints = [
            # LA règle critique de la section 3.2 : au plus une affectation
            # active par lit. Même si deux requêtes arrivent en même temps et
            # que le code a un bug, PostgreSQL refuse la seconde (=> HTTP 409).
            models.UniqueConstraint(
                fields=["lit"],
                condition=Q(fin__isnull=True),
                name="un_patient_actif_par_lit",
            ),
            # Symétrique : un séjour n'occupe qu'un seul lit à la fois.
            models.UniqueConstraint(
                fields=["admission"],
                condition=Q(fin__isnull=True),
                name="un_lit_actif_par_admission",
            ),
            models.CheckConstraint(
                condition=Q(fin__isnull=True) | Q(fin__gt=F("debut")),
                name="affectation_fin_apres_debut",
            ),
        ]

    def __str__(self):
        return f"{self.lit} depuis {self.debut:%Y-%m-%d %H:%M}"


class AssignationSoins(ModeleClinique):
    """
    Lien de soins explicite entre un clinicien et une admission.

    Par défaut, un clinicien voit les patients de SON service (Utilisateur.service).
    Cette table couvre l'autre cas de l'énoncé : les patients « qui lui sont
    assignés » hors de son service (ex. médecin consultant).
    Tout autre accès doit passer par le bris de verre (app audit).
    """

    admission = models.ForeignKey(Admission, on_delete=models.PROTECT, related_name="assignations")
    clinicien = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assignations")
    debut = models.DateTimeField()
    fin = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["admission", "clinicien"],
                condition=Q(fin__isnull=True),
                name="assignation_active_unique",
            ),
        ]
