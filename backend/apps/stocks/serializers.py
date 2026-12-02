from rest_framework import serializers

from apps.stocks.models import AlerteStock, Article, Lot, MouvementStock


class LotSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lot
        fields = ["id", "numero_lot", "date_peremption", "quantite"]


class ArticleSerializer(serializers.ModelSerializer):
    quantite_totale = serializers.IntegerField(read_only=True)
    sous_seuil = serializers.SerializerMethodField()
    lots = LotSerializer(many=True, read_only=True)

    class Meta:
        model = Article
        fields = ["id", "type", "nom", "medicament", "unite", "seuil_alerte", "quantite_totale", "sous_seuil", "lots"]

    def get_sous_seuil(self, article):
        return (article.quantite_totale or 0) <= article.seuil_alerte


class MouvementSerializer(serializers.ModelSerializer):
    lot_numero = serializers.CharField(source="lot.numero_lot", read_only=True)
    article = serializers.CharField(source="lot.article.nom", read_only=True)
    auteur = serializers.SerializerMethodField()

    class Meta:
        model = MouvementStock
        fields = ["id", "cree_le", "article", "lot", "lot_numero", "type", "quantite", "motif", "administration",
                  "auteur"]
        read_only_fields = ["administration"]

    def get_auteur(self, m):
        return m.cree_par.get_full_name() or m.cree_par.username


class ReceptionSerializer(serializers.Serializer):
    article = serializers.PrimaryKeyRelatedField(queryset=Article.objects.all())
    numero_lot = serializers.CharField(max_length=50)
    quantite = serializers.IntegerField(min_value=1, max_value=100000)
    date_peremption = serializers.DateField(required=False, allow_null=True)


class MouvementEntreeSerializer(serializers.Serializer):
    lot = serializers.PrimaryKeyRelatedField(queryset=Lot.objects.all())
    type = serializers.ChoiceField(choices=[MouvementStock.Type.SORTIE, MouvementStock.Type.AJUSTEMENT,
                                            MouvementStock.Type.PEREMPTION])
    quantite = serializers.IntegerField()
    motif = serializers.CharField(max_length=255)

    def validate(self, d):
        if d["quantite"] == 0:
            raise serializers.ValidationError("La quantité ne peut pas être nulle.")
        if d["type"] in (MouvementStock.Type.SORTIE, MouvementStock.Type.PEREMPTION) and d["quantite"] > 0:
            d["quantite"] = -d["quantite"]   # une sortie est toujours négative
        return d


class AlerteSerializer(serializers.ModelSerializer):
    article_nom = serializers.CharField(source="article.nom", read_only=True)

    class Meta:
        model = AlerteStock
        fields = ["id", "article", "article_nom", "quantite_au_declenchement", "cree_le", "resolue_le"]
