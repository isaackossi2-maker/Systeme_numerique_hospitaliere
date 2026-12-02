"""
Rendez-vous et télémédecine, section 3.4.

Même problème de concurrence que les lits, en version « intervalles » :
deux patients ne doivent jamais réserver le même créneau d'un médecin, même
en cliquant à la même milliseconde. Une contrainte UNIQUE ne suffit pas
(14 h 00-14 h 30 et 14 h 15-14 h 45 sont différents mais se CHEVAUCHENT).
PostgreSQL offre la contrainte d'EXCLUSION : « aucune paire de lignes avec
le même médecin ET des intervalles qui se chevauchent (&&) ».
"""
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.db import models
from django.db.models import F, Func, Q

from apps.commun.modeles import ModeleClinique, ModeleHorodate


class TsTzRange(Func):
    """Construit un intervalle de temps PostgreSQL : tstzrange(debut, fin, '[)')."""

    function = "TSTZRANGE"
    output_field = models.DateTimeField()  # type « décoratif », jamais lu en Python


class PlageDisponibilite(ModeleHorodate):
    """Périodes où un médecin accepte des rendez-vous."""

    medecin = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="plages")
    debut = models.DateTimeField()
    fin = models.DateTimeField()
    duree_rdv_minutes = models.PositiveSmallIntegerField(default=30)
    virtuel_permis = models.BooleanField(default=True)

    class Meta:
        ordering = ["debut"]
        constraints = [
            models.CheckConstraint(condition=Q(fin__gt=F("debut")), name="plage_fin_apres_debut"),
            ExclusionConstraint(
                name="plages_sans_chevauchement",
                expressions=[
                    (TsTzRange("debut", "fin"), RangeOperators.OVERLAPS),
                    ("medecin", RangeOperators.EQUAL),
                ],
            ),
        ]


class RendezVous(ModeleClinique):
    class Type(models.TextChoices):
        PRESENTIEL = "presentiel", "En personne"
        VIRTUEL = "virtuel", "Téléconsultation"

    class Statut(models.TextChoices):
        PLANIFIE = "planifie", "Planifié"
        ANNULE = "annule", "Annulé"
        TERMINE = "termine", "Terminé"
        ABSENT = "absent", "Patient absent"

    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="rendez_vous")
    medecin = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="rendez_vous")
    debut = models.DateTimeField()
    fin = models.DateTimeField()
    type = models.CharField(max_length=12, choices=Type.choices, default=Type.PRESENTIEL)
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.PLANIFIE)
    # Motif interne : JAMAIS repris dans les courriels de rappel (section 3.4).
    motif = models.CharField(max_length=255, blank=True)

    # Téléconsultation : jeton aléatoire impossible à deviner (256 bits).
    # Le lien n'est valide que de 15 min avant à 30 min après le rendez-vous.
    jeton_teleconsultation = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    rappel_envoye_le = models.DateTimeField(null=True, blank=True)

    MARGE_AVANT = timedelta(minutes=15)
    MARGE_APRES = timedelta(minutes=30)

    class Meta:
        ordering = ["debut"]
        constraints = [
            models.CheckConstraint(condition=Q(fin__gt=F("debut")), name="rdv_fin_apres_debut"),
            # Deux rendez-vous ACTIFS d'un même médecin ne se chevauchent jamais.
            # Les rendez-vous annulés libèrent le créneau (condition=...).
            ExclusionConstraint(
                name="rdv_sans_chevauchement_par_medecin",
                expressions=[
                    (TsTzRange("debut", "fin"), RangeOperators.OVERLAPS),
                    ("medecin", RangeOperators.EQUAL),
                ],
                condition=~Q(statut="annule"),
            ),
        ]

    def save(self, *args, **kwargs):
        if self.type == self.Type.VIRTUEL and not self.jeton_teleconsultation:
            self.jeton_teleconsultation = secrets.token_urlsafe(32)
        if self.type == self.Type.PRESENTIEL:
            self.jeton_teleconsultation = None
        super().save(*args, **kwargs)

    def lien_valide_a(self, moment) -> bool:
        return (
            self.statut == self.Statut.PLANIFIE
            and self.debut - self.MARGE_AVANT <= moment <= self.fin + self.MARGE_APRES
        )

    @property
    def salle_jitsi(self) -> str:
        # Le nom de salle dérive du jeton : imprévisible, unique par rendez-vous.
        return f"hsc-{self.jeton_teleconsultation}"
