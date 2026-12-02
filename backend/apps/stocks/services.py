"""
Logique métier des stocks : mouvements, sorties liées aux administrations, alertes.

Règle d'or : le solde d'un lot (Lot.quantite) et le journal (MouvementStock)
changent TOUJOURS ensemble, dans une transaction, avec le lot verrouillé.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.stocks.models import AlerteStock, Article, Lot, MouvementStock


def quantite_totale(article: Article) -> int:
    return article.lots.aggregate(total=Sum("quantite"))["total"] or 0


def verifier_seuil(article: Article):
    """Ouvre une alerte si le total passe sous le seuil, la ferme quand il remonte."""
    total = quantite_totale(article)
    ouverte = article.alertes.filter(resolue_le__isnull=True).first()
    if total <= article.seuil_alerte and ouverte is None:
        alerte = AlerteStock.objects.create(article=article, quantite_au_declenchement=total)
        # La notification part APRÈS le commit : si la transaction échoue, pas de faux courriel.
        from apps.stocks.taches import notifier_alerte

        transaction.on_commit(lambda: notifier_alerte.delay(alerte.pk))
        return alerte
    if total > article.seuil_alerte and ouverte is not None:
        ouverte.resolue_le = timezone.now()
        ouverte.save(update_fields=["resolue_le", "modifie_le"])
    return None


@transaction.atomic
def enregistrer_mouvement(auteur, lot_id, type_mvt, quantite: int, motif="", administration=None) -> MouvementStock:
    """`quantite` est signée : + pour une entrée, - pour une sortie."""
    lot = Lot.objects.select_for_update().select_related("article").get(pk=lot_id)
    if lot.quantite + quantite < 0:
        raise ValidationError(f"Stock insuffisant dans le lot {lot.numero_lot} ({lot.quantite} disponible(s)).")
    lot.quantite += quantite
    lot.save(update_fields=["quantite", "modifie_le"])   # la contrainte CHECK >= 0 reste le filet de sécurité
    mouvement = MouvementStock.objects.create(
        cree_par=auteur, lot=lot, type=type_mvt, quantite=quantite, motif=motif, administration=administration,
    )
    verifier_seuil(lot.article)
    return mouvement


@transaction.atomic
def recevoir(auteur, article: Article, numero_lot: str, quantite: int, date_peremption=None) -> Lot:
    if quantite <= 0:
        raise ValidationError("La quantité reçue doit être positive.")
    lot, _ = Lot.objects.get_or_create(
        article=article, numero_lot=numero_lot, defaults={"date_peremption": date_peremption},
    )
    enregistrer_mouvement(auteur, lot.pk, MouvementStock.Type.ENTREE, quantite, "Réception")
    lot.refresh_from_db()
    return lot


@transaction.atomic
def sortir_pour_administration(auteur, administration) -> list[MouvementStock]:
    """
    Lien prescription -> stock (section 3.5). On sort d'abord des lots qui
    périment le plus tôt (PEPS : premier expiré, premier sorti), en sautant
    les lots déjà périmés. Si la dose est répartie sur deux lots, on crée
    deux mouvements.
    """
    medicament = administration.prescription.medicament
    article = Article.objects.filter(medicament=medicament).first()
    if article is None:
        raise ValidationError(f"« {medicament} » n'est pas géré en stock.")
    aujourdhui = timezone.localdate()
    lots = list(
        Lot.objects.select_for_update()
        .filter(article=article, quantite__gt=0)
        .exclude(date_peremption__lt=aujourdhui)
        .order_by("date_peremption", "pk")
    )
    reste = administration.quantite
    if sum(lot.quantite for lot in lots) < reste:
        raise ValidationError(f"Stock insuffisant pour « {medicament} ».")
    mouvements = []
    for lot in lots:
        if reste == 0:
            break
        pris = min(reste, lot.quantite)
        mouvements.append(enregistrer_mouvement(
            auteur, lot.pk, MouvementStock.Type.SORTIE, -pris, "Administration", administration=administration,
        ))
        reste -= pris
    return mouvements
