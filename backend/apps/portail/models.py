"""
Portail patient et droits de la Loi 25, sections 3.6 et 5.3.
"""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.commun.modeles import ModeleClinique

DELAI_LEGAL = timedelta(days=30)   # Loi 25 : réponse dans les 30 jours


class Finalite(models.TextChoices):
    """Un consentement se donne PAR FINALITÉ, jamais « en bloc »."""

    RAPPELS_COURRIEL = "rappels_courriel", "Recevoir des rappels de rendez-vous par courriel"
    TELECONSULTATION = "teleconsultation", "Participer à des téléconsultations vidéo"
    RESULTATS_PORTAIL = "resultats_portail", "Consulter mes résultats dans le portail"
    RECHERCHE = "recherche", "Utilisation de mes données anonymisées pour la recherche"
    COMMUNICATION_PROCHE = "communication_proche", "Communication d'informations à un proche désigné"


class ConsentementEvenement(ModeleClinique):
    """
    Chaque décision (accorder / retirer) est une NOUVELLE ligne : on garde
    l'historique complet, daté, de qui a consenti à quoi et quand. L'état
    actuel d'une finalité = la décision la plus récente.

    Confidentialité par défaut : AUCUNE ligne = consentement NON accordé.
    """

    class Mode(models.TextChoices):
        PORTAIL = "portail", "Portail (par le patient)"
        PAPIER = "papier", "Formulaire papier (saisi par l'admission)"

    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="consentements")
    finalite = models.CharField(max_length=30, choices=Finalite.choices)
    accorde = models.BooleanField()
    mode = models.CharField(max_length=10, choices=Mode.choices)
    # Version du texte présenté au patient : un consentement « éclairé »
    # porte sur un texte précis.
    version_texte = models.CharField(max_length=20, default="2026-1")

    class Meta:
        ordering = ["-cree_le"]
        indexes = [models.Index(fields=["patient", "finalite", "-cree_le"], name="consentement_etat_idx")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Un consentement ne se modifie pas : on enregistre une nouvelle décision.")
        super().save(*args, **kwargs)


def etat_consentements(patient) -> dict[str, bool]:
    """État actuel de chaque finalité (False par défaut)."""
    etat = {f.value: False for f in Finalite}
    for evt in ConsentementEvenement.objects.filter(patient=patient).order_by("cree_le"):
        etat[evt.finalite] = evt.accorde
    return etat


def a_consenti(patient, finalite: Finalite) -> bool:
    dernier = (
        ConsentementEvenement.objects.filter(patient=patient, finalite=finalite)
        .order_by("-cree_le").values_list("accorde", flat=True).first()
    )
    return bool(dernier)


class DemandeDroit(ModeleClinique):
    """Demande d'accès, de rectification ou de portabilité (Loi 25)."""

    class Type(models.TextChoices):
        ACCES = "acces", "Accès à mes renseignements"
        RECTIFICATION = "rectification", "Rectification d'un renseignement"
        PORTABILITE = "portabilite", "Portabilité (export structuré)"

    class Statut(models.TextChoices):
        RECUE = "recue", "Reçue"
        EN_TRAITEMENT = "en_traitement", "En traitement"
        COMPLETEE = "completee", "Complétée"
        REFUSEE = "refusee", "Refusée (motivée)"

    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="demandes")
    type = models.CharField(max_length=15, choices=Type.choices)
    description = models.TextField(blank=True)
    statut = models.CharField(max_length=15, choices=Statut.choices, default=Statut.RECUE)
    echeance = models.DateTimeField(editable=False)
    traitee_le = models.DateTimeField(null=True, blank=True)
    traitee_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )
    reponse = models.TextField(blank=True)

    class Meta:
        ordering = ["echeance"]
        constraints = [
            # Un refus doit être motivé (la Loi 25 l'exige).
            models.CheckConstraint(condition=~Q(statut="refusee") | ~Q(reponse=""), name="refus_motive"),
        ]

    def save(self, *args, **kwargs):
        if not self.echeance:
            self.echeance = (self.cree_le or timezone.now()) + DELAI_LEGAL
        super().save(*args, **kwargs)

    @property
    def jours_restants(self) -> int:
        return (self.echeance - timezone.now()).days

    @property
    def en_retard(self) -> bool:
        return self.statut in (self.Statut.RECUE, self.Statut.EN_TRAITEMENT) and timezone.now() > self.echeance
