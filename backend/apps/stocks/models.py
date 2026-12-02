"""
Gestion des stocks, section 3.5.

Comparaison intéressante avec les lits :
- Pour les lits, on DÉDUIT l'occupation (pas de champ « occupe »).
- Pour les stocks, on garde un SOLDE (`Lot.quantite`) EN PLUS du journal des
  mouvements. Pourquoi cette différence ? Recalculer la somme de milliers de
  mouvements à chaque affichage coûte cher, alors qu'un lit n'a qu'une seule
  affectation active.
  Le prix à payer : le solde et les mouvements doivent rester cohérents. On
  les modifie donc TOUJOURS ensemble, dans une transaction, avec
  select_for_update() sur le lot (même problème de concurrence que les lits),
  et la base interdit un solde négatif.
"""
from django.db import models
from django.db.models import Q

from apps.commun.modeles import ModeleClinique, ModeleHorodate


class Article(ModeleHorodate):
    """Ce qu'on gère en stock : un médicament OU du matériel (gants, seringues...)."""

    class Type(models.TextChoices):
        MEDICAMENT = "medicament", "Médicament"
        MATERIEL = "materiel", "Matériel"

    type = models.CharField(max_length=12, choices=Type.choices)
    nom = models.CharField(max_length=200)
    medicament = models.OneToOneField(
        "referentiel.Medicament", on_delete=models.PROTECT, null=True, blank=True, related_name="article",
    )
    unite = models.CharField(max_length=30)              # comprimé, boîte, fiole...
    # Seuil d'alerte (section 3.5) : sous ce total, on notifie le gestionnaire.
    seuil_alerte = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["nom"]
        constraints = [
            # Un médicament en stock est relié au catalogue ; le matériel non.
            models.CheckConstraint(
                condition=(
                    Q(type="medicament", medicament__isnull=False)
                    | Q(type="materiel", medicament__isnull=True)
                ),
                name="article_type_coherent",
            ),
        ]

    def __str__(self):
        return self.nom


class Lot(ModeleHorodate):
    """Un lot reçu : numéro du fabricant, date de péremption, quantité restante."""

    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name="lots")
    numero_lot = models.CharField(max_length=50)
    date_peremption = models.DateField(null=True, blank=True)
    quantite = models.IntegerField(default=0)

    class Meta:
        ordering = ["date_peremption"]   # on sort d'abord ce qui périme en premier (PEPS)
        constraints = [
            models.UniqueConstraint(fields=["article", "numero_lot"], name="lot_unique_par_article"),
            # Filet de sécurité : jamais de stock négatif, même en cas de
            # sorties simultanées.
            models.CheckConstraint(condition=Q(quantite__gte=0), name="lot_quantite_non_negative"),
        ]

    def __str__(self):
        return f"{self.article} · lot {self.numero_lot}"


class MouvementStock(ModeleClinique):
    """
    Journal des entrées, sorties et ajustements. On n'en supprime jamais :
    une erreur se corrige par un mouvement d'ajustement.
    `quantite` est signée : positive pour une entrée, négative pour une sortie.
    """

    class Type(models.TextChoices):
        ENTREE = "entree", "Entrée (réception)"
        SORTIE = "sortie", "Sortie"
        AJUSTEMENT = "ajustement", "Ajustement d'inventaire"
        PEREMPTION = "peremption", "Retrait pour péremption"

    lot = models.ForeignKey(Lot, on_delete=models.PROTECT, related_name="mouvements")
    type = models.CharField(max_length=12, choices=Type.choices)
    quantite = models.IntegerField()
    motif = models.CharField(max_length=255, blank=True)
    # Lien prescription -> stock : la ou les sorties causées par une
    # administration (plusieurs si la dose est prise sur deux lots).
    administration = models.ForeignKey(
        "dme.AdministrationMedicament", on_delete=models.PROTECT,
        null=True, blank=True, related_name="mouvements_stock",
    )

    class Meta:
        ordering = ["-cree_le"]
        constraints = [
            models.CheckConstraint(condition=~Q(quantite=0), name="mouvement_quantite_non_nulle"),
            models.CheckConstraint(
                condition=(
                    Q(type="entree", quantite__gt=0)
                    | Q(type__in=["sortie", "peremption"], quantite__lt=0)
                    | Q(type="ajustement")
                ),
                name="mouvement_signe_coherent",
            ),
        ]


class AlerteStock(ModeleHorodate):
    """
    Trace d'un franchissement du seuil. Sert aux notifications ET à
    l'indicateur SMART « durée des ruptures » (resolue_le - cree_le).
    """

    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name="alertes")
    quantite_au_declenchement = models.IntegerField()
    resolue_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            # Une seule alerte ouverte par article (pas de doublons de notification).
            models.UniqueConstraint(
                fields=["article"], condition=Q(resolue_le__isnull=True), name="une_alerte_ouverte_par_article",
            ),
        ]
