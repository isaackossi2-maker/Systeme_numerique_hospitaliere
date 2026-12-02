"""
Traçabilité, section 5.2.

- EvenementAudit : QUI a fait QUOI sur QUEL dossier, QUAND (consultations
  comprises). En AJOUT SEULEMENT.
- Historique     : l'ancienne et la nouvelle valeur de chaque modification
  d'un élément du DME (section 3.3).
- AccesUrgence   : le « bris de verre », tracé à part et révisé chaque semaine.

Les références aux patients et aux objets sont stockées comme de simples
identifiants, SANS clé étrangère : le journal doit rester lisible et intact
quoi qu'il arrive aux autres tables. Il sera aussi exporté vers un stockage
immuable (WORM).
"""
import json
import uuid

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models

from apps.commun.chiffrement import ChampChiffre


class AjoutSeulementQuerySet(models.QuerySet):
    """Empêche les modifications et suppressions EN MASSE via l'ORM.

    Sans ça, `EvenementAudit.objects.all().delete()` contournerait les
    méthodes save()/delete() de l'instance. Le blindage final sera fait dans
    PostgreSQL (REVOKE UPDATE, DELETE + déclencheur) à l'étape J2.
    """

    def update(self, **kwargs):
        raise PermissionDenied("Journal en ajout seulement.")

    def delete(self):
        raise PermissionDenied("Journal en ajout seulement.")


class ModeleAjoutSeulement(models.Model):
    objects = AjoutSeulementQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("Journal en ajout seulement : modification interdite.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("Journal en ajout seulement : suppression interdite.")


class EvenementAudit(ModeleAjoutSeulement):
    class Action(models.TextChoices):
        CONNEXION = "connexion", "Connexion"
        ECHEC_CONNEXION = "echec_connexion", "Échec de connexion"
        CONSULTATION = "consultation", "Consultation"
        CREATION = "creation", "Création"
        MODIFICATION = "modification", "Modification"
        SIGNATURE = "signature", "Signature"
        EXPORT = "export", "Export"
        ACCES_REFUSE = "acces_refuse", "Accès refusé (403)"
        BRIS_DE_VERRE = "bris_de_verre", "Accès d'urgence"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    horodatage = models.DateTimeField(auto_now_add=True, db_index=True)
    # SET_NULL serait une erreur : on perdrait l'auteur. PROTECT : un compte
    # présent dans le journal ne peut pas être supprimé (on le désactive).
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )
    roles = models.JSONField(default=list)            # rôles au moment de l'action
    action = models.CharField(max_length=20, choices=Action.choices)
    ressource_type = models.CharField(max_length=50)  # « dme.NoteClinique »
    ressource_id = models.CharField(max_length=64, blank=True)
    # Permet au patient de voir « qui a consulté mon dossier » (section 3.6).
    patient_id = models.UUIDField(null=True, blank=True, db_index=True)
    adresse_ip = models.GenericIPAddressField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)   # jamais de contenu clinique ici

    class Meta:
        ordering = ["-horodatage"]

    def __str__(self):
        return f"{self.horodatage:%Y-%m-%d %H:%M} {self.action} {self.ressource_type}"


class Historique(ModeleAjoutSeulement):
    """Ancienne et nouvelle valeur de chaque champ modifié."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    horodatage = models.DateTimeField(auto_now_add=True)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    ressource_type = models.CharField(max_length=50)
    ressource_id = models.CharField(max_length=64, db_index=True)
    # {"contenu": {"avant": "...", "apres": "..."}, "statut": {...}}
    # CHIFFRÉ : l'historique d'une note contient le texte clinique. Stocker
    # l'ancienne valeur en clair ici annulerait le chiffrement de la note !
    changements_json = ChampChiffre()

    class Meta:
        ordering = ["horodatage"]
        indexes = [models.Index(fields=["ressource_type", "ressource_id"], name="historique_ressource_idx")]

    def __str__(self):
        return f"{self.ressource_type} {self.ressource_id} ({self.horodatage:%Y-%m-%d %H:%M})"

    @property
    def changements(self) -> dict:
        return json.loads(self.changements_json)


class AccesUrgence(models.Model):
    """
    Bris de verre (section 5.2) : un clinicien ouvre le dossier d'un patient
    hors de son lien de soins. Il DOIT justifier, l'accès EXPIRE, et un
    responsable le RÉVISE.
    Ce n'est pas un ModeleAjoutSeulement : la révision met à jour la ligne.
    L'ouverture elle-même est aussi écrite dans EvenementAudit, qui reste
    la trace immuable.
    """

    class Decision(models.TextChoices):
        JUSTIFIE = "justifie", "Justifié"
        INJUSTIFIE = "injustifie", "Injustifié (suivi requis)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    clinicien = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="acces_urgence")
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="+")
    justification = models.TextField()
    debut = models.DateTimeField(auto_now_add=True)
    expire_le = models.DateTimeField()

    revise_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )
    revise_le = models.DateTimeField(null=True, blank=True)
    decision = models.CharField(max_length=12, choices=Decision.choices, blank=True)
    commentaire_revision = models.TextField(blank=True)

    class Meta:
        ordering = ["-debut"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(justification=""), name="bris_de_verre_justifie"),
            models.CheckConstraint(condition=models.Q(expire_le__gt=models.F("debut")),
                                   name="bris_de_verre_expire_apres_debut"),
        ]

    def __str__(self):
        return f"Accès d'urgence de {self.clinicien} au dossier {self.patient_id}"
