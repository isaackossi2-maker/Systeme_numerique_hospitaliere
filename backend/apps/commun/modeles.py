"""
Briques réutilisées par tous les modèles.

Ce module n'est pas une app Django : il ne contient que des modèles
abstraits (aucune table n'est créée pour eux).
"""
import uuid

from django.conf import settings
from django.db import models


class ModeleHorodate(models.Model):
    """Ajoute la date de création et de dernière modification."""

    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ModeleClinique(ModeleHorodate):
    """
    Base de toute donnée clinique ou nominative.

    - Clé primaire UUID : un identifiant séquentiel (1, 2, 3...) dans une URL
      révèle le volume de patients et invite à « deviner » les dossiers voisins
      (OWASP : IDOR, Broken Access Control). Un UUID n'est pas devinable.
      Attention : ce n'est PAS un contrôle d'accès, juste une défense en plus.
    - cree_par : qui a saisi l'information (traçabilité, section 5.2).
      PROTECT : on ne supprime jamais un compte qui a produit des données
      cliniques ; on le désactive.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cree_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",   # pas de relation inverse : inutile et encombrante
    )

    class Meta:
        abstract = True
