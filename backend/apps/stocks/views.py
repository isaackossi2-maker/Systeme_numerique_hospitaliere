from django.db.models import Prefetch, Sum
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.stocks import services
from apps.stocks.models import AlerteStock, Article, Lot, MouvementStock
from apps.stocks.serializers import (
    AlerteSerializer,
    ArticleSerializer,
    LotSerializer,
    MouvementEntreeSerializer,
    MouvementSerializer,
    ReceptionSerializer,
)


class ArticleVue(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                 mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = ArticleSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permissions_par_action = {
        "list": "stocks.lire", "retrieve": "stocks.lire",
        "create": "stocks.ecrire", "partial_update": "stocks.ecrire",
        "recevoir": "stocks.ecrire",
    }

    def get_queryset(self):
        qs = Article.objects.annotate(quantite_totale=Sum("lots__quantite")).prefetch_related(
            Prefetch("lots", queryset=Lot.objects.filter(quantite__gt=0))).order_by("nom")
        if q := self.request.query_params.get("q"):
            qs = qs.filter(nom__icontains=q)
        if self.request.query_params.get("sous_seuil") == "1":
            qs = [a for a in qs if (a.quantite_totale or 0) <= a.seuil_alerte]
        return qs

    @action(detail=False, methods=["post"])
    def recevoir(self, request):
        """Réception d'une livraison : crée le lot au besoin et enregistre l'entrée."""
        entree = ReceptionSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        lot = services.recevoir(request.user, d["article"], d["numero_lot"], d["quantite"], d.get("date_peremption"))
        return Response(LotSerializer(lot).data, status=201)


class MouvementVue(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Journal des mouvements. Pas de modification ni de suppression : on corrige par un ajustement."""

    serializer_class = MouvementSerializer
    permissions_par_action = {"list": "stocks.lire", "create": "stocks.ecrire"}

    def get_queryset(self):
        qs = MouvementStock.objects.select_related("lot__article", "cree_par")
        if article := self.request.query_params.get("article"):
            qs = qs.filter(lot__article_id=article)
        return qs

    def create(self, request):
        entree = MouvementEntreeSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        mouvement = services.enregistrer_mouvement(request.user, d["lot"].pk, d["type"], d["quantite"], d["motif"])
        return Response(MouvementSerializer(mouvement).data, status=201)


class AlerteVue(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AlerteSerializer
    permissions_par_action = {"list": "stocks.lire"}

    def get_queryset(self):
        qs = AlerteStock.objects.select_related("article")
        if self.request.query_params.get("ouvertes") == "1":
            qs = qs.filter(resolue_le__isnull=True)
        return qs.order_by("-cree_le")
