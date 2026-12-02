"""
Identité des patients.

Minimisation (Loi 25, section 5.1) : on ne collecte que ce qui sert à un
processus précis. Chaque champ ci-dessous est justifié en commentaire.
Toutes les données de développement sont FICTIVES.
"""
from django.conf import settings
from django.db import models

from apps.commun.chiffrement import ChampChiffre, empreinte
from apps.commun.modeles import ModeleClinique


class Sexe(models.TextChoices):
    FEMININ = "F", "Féminin"
    MASCULIN = "M", "Masculin"
    AUTRE = "X", "Autre / non précisé"


class Patient(ModeleClinique):
    # --- Identité : nécessaire pour identifier le patient sans erreur ---------
    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    date_naissance = models.DateField()
    sexe = models.CharField(max_length=1, choices=Sexe.choices)  # utile cliniquement (doses, examens)

    # --- Numéro d'assurance maladie (NAM) : le champ le plus sensible --------
    # Il est chiffré au niveau applicatif (section 5.1) avec une clé gardée
    # dans Vault, jamais dans la base. Problème : on ne peut pas chercher
    # « WHERE nam = ... » sur un texte chiffré, car chaque chiffrement donne un
    # résultat différent.
    # Solution classique, l'« index aveugle » (blind index) :
    #   nam_chiffre   = chiffrement AES-GCM du NAM (réversible, pour l'affichage)
    #   nam_empreinte = HMAC-SHA256(NAM, autre clé secrète) (irréversible,
    #                   toujours la même pour un même NAM => on peut chercher
    #                   et imposer l'unicité).
    # Voir apps/commun/chiffrement.py.
    nam = ChampChiffre()
    nam_empreinte = models.CharField(max_length=64, unique=True, editable=False)

    # --- Coordonnées : nécessaires aux rappels de rendez-vous -----------------
    courriel = models.EmailField(blank=True)
    telephone = models.CharField(max_length=20, blank=True)

    # --- Lien avec le compte du portail patient (facultatif) ------------------
    # Un patient n'a pas forcément de compte : il peut ne jamais s'inscrire.
    compte = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="dossier_patient",
    )

    class Meta:
        ordering = ["nom", "prenom"]
        indexes = [
            # Détection des doublons (section 3.2). PAS unique : deux vraies
            # personnes peuvent avoir le même nom et la même date de naissance.
            # L'application AVERTIT l'agent ; seul le NAM est vraiment unique.
            models.Index(fields=["nom", "prenom", "date_naissance"], name="patient_doublon_idx"),
        ]

    def save(self, *args, **kwargs):
        # L'empreinte suit TOUJOURS le NAM : impossible de les désynchroniser.
        self.nam_empreinte = empreinte(self.nam)
        super().save(*args, **kwargs)

    @property
    def nam_masque(self) -> str:
        """Affichage minimal : « TREM •••• 0112 ». On ne montre le NAM complet qu'en cas de besoin."""
        if not self.nam:
            return ""
        return f"{self.nam[:4]} •••• {self.nam[-4:]}"

    def __str__(self):
        return f"{self.nom.upper()}, {self.prenom}"


# Alphabet sans caractères ambigus (pas de 0/O, 1/I/L) : le code se dicte et se recopie sans erreur.
ALPHABET_CODE = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class CodeActivation(ModeleClinique):
    """
    Code remis par l'admission pour relier un compte du portail à un dossier EXISTANT.

    Pourquoi un code ? Le NAM et la date de naissance ne prouvent pas l'identité :
    un proche les connaît. Le code est remis en personne (ou par un canal vérifié),
    il est à usage unique, expire après 7 jours, et n'est stocké que sous forme
    d'empreinte HMAC (comme un mot de passe) : un vol de la base ne le révèle pas.
    31^8 ≈ 850 milliards de combinaisons, et 5 essais par heure au maximum.
    """

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="codes_activation")
    code_empreinte = models.CharField(max_length=64, unique=True, editable=False)
    expire_le = models.DateTimeField()
    utilise_le = models.DateTimeField(null=True, blank=True)
    annule_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-cree_le"]

    def __str__(self):
        return f"Code d'activation de {self.patient} (expire {self.expire_le:%Y-%m-%d})"

    @staticmethod
    def normaliser(code: str) -> str:
        return "".join(c for c in code.upper() if c.isalnum())

    @classmethod
    def generer(cls, auteur, patient):
        """Crée un code et renvoie (objet, code EN CLAIR). Le clair n'est montré qu'une fois."""
        import secrets
        from datetime import timedelta

        from django.conf import settings
        from django.utils import timezone

        maintenant = timezone.now()
        # Un seul code valide à la fois : les précédents sont annulés.
        cls.objects.filter(patient=patient, utilise_le__isnull=True, annule_le__isnull=True).update(
            annule_le=maintenant)
        clair = "".join(secrets.choice(ALPHABET_CODE) for _ in range(8))
        objet = cls.objects.create(
            cree_par=auteur, patient=patient, code_empreinte=empreinte(f"activation:{clair}"),
            expire_le=maintenant + timedelta(days=settings.CODE_ACTIVATION_DUREE_JOURS),
        )
        return objet, f"{clair[:4]}-{clair[4:]}"

    @classmethod
    def trouver_valide(cls, code: str):
        from django.utils import timezone

        return cls.objects.filter(
            code_empreinte=empreinte(f"activation:{cls.normaliser(code)}"),
            utilise_le__isnull=True, annule_le__isnull=True, expire_le__gt=timezone.now(),
        ).select_related("patient").first()
