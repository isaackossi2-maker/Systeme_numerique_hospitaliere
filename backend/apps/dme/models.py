"""
Dossier médical électronique (DME), section 3.3.

Le dossier appartient au PATIENT (il le suit d'un séjour à l'autre). Chaque
élément est rattaché au patient, et facultativement à l'admission pendant
laquelle il a été saisi.

Historisation : chaque modification (auteur, date, ancienne et nouvelle
valeur) est enregistrée dans audit.Historique. Ce module définit en plus
les règles propres au DME : immuabilité des notes signées, addenda.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.commun.chiffrement import ChampChiffre
from apps.commun.modeles import ModeleClinique


class ElementDossier(ModeleClinique):
    """Base abstraite : tout élément du DME appartient à un patient."""

    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="+")
    admission = models.ForeignKey(
        "admissions.Admission", on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )

    class Meta:
        abstract = True


# --- Antécédents, allergies, diagnostics -------------------------------------

class Antecedent(ElementDossier):
    class Type(models.TextChoices):
        MEDICAL = "medical", "Médical"
        CHIRURGICAL = "chirurgical", "Chirurgical"
        FAMILIAL = "familial", "Familial"

    type = models.CharField(max_length=20, choices=Type.choices)
    description = models.TextField()
    date_debut = models.DateField(null=True, blank=True)


class Allergie(ElementDossier):
    class Severite(models.TextChoices):
        LEGERE = "legere", "Légère"
        MODEREE = "moderee", "Modérée"
        GRAVE = "grave", "Grave (anaphylaxie)"

    class Statut(models.TextChoices):
        ACTIVE = "active", "Active"
        REFUTEE = "refutee", "Réfutée"   # on ne supprime pas : on documente l'erreur

    # Lien vers le principe actif => détection automatique des conflits avec
    # une prescription (section 3.3). Champ texte libre pour le reste
    # (arachides, latex...).
    principe_actif = models.ForeignKey(
        "referentiel.PrincipeActif", on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )
    substance_libre = models.CharField(max_length=150, blank=True)
    reaction = models.CharField(max_length=255, blank=True)
    severite = models.CharField(max_length=10, choices=Severite.choices)
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.ACTIVE)

    class Meta:
        constraints = [
            # Une allergie doit désigner QUELQUE CHOSE.
            models.CheckConstraint(
                condition=Q(principe_actif__isnull=False) | ~Q(substance_libre=""),
                name="allergie_a_une_substance",
            ),
        ]


class Diagnostic(ElementDossier):
    class Statut(models.TextChoices):
        PROVISOIRE = "provisoire", "Provisoire"
        CONFIRME = "confirme", "Confirmé"
        RESOLU = "resolu", "Résolu"
        ERRONE = "errone", "Erroné"

    # CIM-10 : classification internationale des maladies. Facilite un futur
    # échange HL7 FHIR (ressource « Condition »).
    code_cim10 = models.CharField(max_length=10, blank=True)
    libelle = models.CharField(max_length=255)
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.PROVISOIRE)


# --- Notes cliniques : brouillon, signature, addenda --------------------------

class NoteClinique(ElementDossier):
    """
    Cycle de vie :
        BROUILLON --(signer)--> SIGNEE   (définitif)

    - Un brouillon peut être modifié (chaque version va dans l'historique).
    - Une note SIGNÉE n'est JAMAIS modifiée ni effacée. Pour la corriger,
      on crée une nouvelle note de type ADDENDA qui pointe vers elle
      (`note_parente`). Le dossier montre la note d'origine ET ses addenda :
      on voit ce qui était écrit, et la correction.
    """

    class Type(models.TextChoices):
        EVOLUTION = "evolution", "Note d'évolution"
        ADMISSION = "admission", "Note d'admission"
        CONSULTATION = "consultation", "Consultation"
        CONGE = "conge", "Résumé de congé"
        ADDENDA = "addenda", "Addenda"

    class Statut(models.TextChoices):
        BROUILLON = "brouillon", "Brouillon"
        SIGNEE = "signee", "Signée"

    type = models.CharField(max_length=20, choices=Type.choices)
    # Contenu clinique : chiffré au niveau applicatif (section 5.1).
    contenu = ChampChiffre()
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.BROUILLON)
    signee_le = models.DateTimeField(null=True, blank=True)
    signee_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )
    note_parente = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="addenda",
    )

    class Meta:
        ordering = ["-cree_le"]
        constraints = [
            # Signée <=> a une date et un signataire (pas d'état incohérent).
            models.CheckConstraint(
                condition=(
                    Q(statut="signee", signee_le__isnull=False, signee_par__isnull=False)
                    | Q(statut="brouillon", signee_le__isnull=True, signee_par__isnull=True)
                ),
                name="note_signature_coherente",
            ),
            # Un addenda a toujours une note parente, et seul un addenda en a une.
            models.CheckConstraint(
                condition=(
                    Q(type="addenda", note_parente__isnull=False)
                    | (~Q(type="addenda") & Q(note_parente__isnull=True))
                ),
                name="addenda_a_une_parente",
            ),
        ]

    def save(self, *args, **kwargs):
        # Première ligne de défense (couche application). La seconde sera un
        # déclencheur PostgreSQL qui refuse tout UPDATE/DELETE d'une note
        # signée, même si quelqu'un contourne Django.
        if self.pk and not self._state.adding:
            ancien = NoteClinique.objects.filter(pk=self.pk).values_list("statut", flat=True).first()
            if ancien == self.Statut.SIGNEE:
                raise ValidationError("Une note signée ne peut pas être modifiée : ajoutez un addenda.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.statut == self.Statut.SIGNEE:
            raise ValidationError("Une note signée ne peut jamais être supprimée.")
        super().delete(*args, **kwargs)


# --- Soins infirmiers et signes vitaux ---------------------------------------

class SigneVital(ElementDossier):
    """
    Une ligne = une prise de signes vitaux. Colonnes typées plutôt qu'un
    modèle générique « nom/valeur » : validation simple, requêtes rapides,
    graphiques faciles. Les bornes rejettent les fautes de frappe évidentes.
    """

    mesure_le = models.DateTimeField()
    temperature_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    frequence_cardiaque = models.PositiveSmallIntegerField(null=True, blank=True)
    frequence_respiratoire = models.PositiveSmallIntegerField(null=True, blank=True)
    tension_systolique = models.PositiveSmallIntegerField(null=True, blank=True)
    tension_diastolique = models.PositiveSmallIntegerField(null=True, blank=True)
    saturation_o2 = models.PositiveSmallIntegerField(null=True, blank=True)
    douleur = models.PositiveSmallIntegerField(null=True, blank=True)   # échelle 0 à 10

    class Meta:
        ordering = ["-mesure_le"]
        constraints = [
            models.CheckConstraint(condition=Q(temperature_c__range=(25, 45)) | Q(temperature_c__isnull=True),
                                   name="sv_temperature_plausible"),
            models.CheckConstraint(condition=Q(frequence_cardiaque__lte=300) | Q(frequence_cardiaque__isnull=True),
                                   name="sv_fc_plausible"),
            models.CheckConstraint(condition=Q(saturation_o2__lte=100) | Q(saturation_o2__isnull=True),
                                   name="sv_spo2_plausible"),
            models.CheckConstraint(condition=Q(douleur__lte=10) | Q(douleur__isnull=True), name="sv_douleur_0_10"),
        ]


class SoinInfirmier(ElementDossier):
    realise_le = models.DateTimeField()
    description = models.TextField()


# --- Prescriptions et administration -----------------------------------------

class Prescription(ElementDossier):
    class Statut(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDUE = "suspendue", "Suspendue"
        TERMINEE = "terminee", "Terminée"
        ANNULEE = "annulee", "Annulée"

    # Le prescripteur est `cree_par` (hérité) : seul un médecin peut créer
    # une prescription, ce que l'API vérifiera.
    medicament = models.ForeignKey("referentiel.Medicament", on_delete=models.PROTECT, related_name="+")
    dose = models.CharField(max_length=50)            # « 500 mg »
    voie = models.CharField(max_length=30)            # orale, IV, IM...
    frequence = models.CharField(max_length=50)       # « q8h », « die »...
    debut = models.DateTimeField()
    fin = models.DateTimeField(null=True, blank=True)
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.ACTIVE)

    # Conflit avec une allergie connue (section 3.3) : l'application AFFICHE une
    # alerte. Si le médecin passe outre (ça arrive, en connaissance de cause),
    # il doit le justifier, et c'est tracé.
    alerte_allergie_ignoree = models.BooleanField(default=False)
    justification_derogation = models.TextField(blank=True)

    class Meta:
        ordering = ["-debut"]
        constraints = [
            models.CheckConstraint(
                condition=Q(alerte_allergie_ignoree=False) | ~Q(justification_derogation=""),
                name="derogation_allergie_justifiee",
            ),
        ]


class AdministrationMedicament(ModeleClinique):
    """
    Un infirmier donne (ou non) une dose prescrite. L'administration « donnée »
    déclenche une SORTIE DE STOCK (stocks.MouvementStock pointe vers elle) :
    c'est le lien prescription -> stock de la section 3.5.
    """

    class Statut(models.TextChoices):
        DONNEE = "donnee", "Donnée"
        REFUSEE = "refusee", "Refusée par le patient"
        OMISE = "omise", "Omise"

    prescription = models.ForeignKey(Prescription, on_delete=models.PROTECT, related_name="administrations")
    administree_le = models.DateTimeField()
    quantite = models.PositiveIntegerField()     # en unités de stock (ex. 1 comprimé)
    statut = models.CharField(max_length=10, choices=Statut.choices)
    remarque = models.CharField(max_length=255, blank=True)


# --- Résultats d'examens ------------------------------------------------------

class ResultatExamen(ElementDossier):
    type_examen = models.CharField(max_length=150)     # « Hémoglobine », « Radiographie pulmonaire »
    valeur = models.CharField(max_length=100, blank=True)
    unite = models.CharField(max_length=30, blank=True)
    valeurs_reference = models.CharField(max_length=100, blank=True)
    interpretation = models.TextField(blank=True)
    preleve_le = models.DateTimeField()

    # Confidentialité par défaut (Loi 25) : un résultat n'est PAS visible dans
    # le portail tant que le médecin ne l'a pas publié explicitement.
    publie_au_patient = models.BooleanField(default=False)
    publie_le = models.DateTimeField(null=True, blank=True)
    publie_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )

    class Meta:
        ordering = ["-preleve_le"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(publie_au_patient=False, publie_le__isnull=True)
                    | Q(publie_au_patient=True, publie_le__isnull=False, publie_par__isnull=False)
                ),
                name="publication_resultat_coherente",
            ),
        ]
