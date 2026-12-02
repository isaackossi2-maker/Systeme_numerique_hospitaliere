from rest_framework import mixins, serializers, viewsets

from apps.referentiel.models import Medicament, PrincipeActif


class PrincipeActifSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrincipeActif
        fields = ["id", "nom", "classe"]


class MedicamentSerializer(serializers.ModelSerializer):
    principes_actifs = PrincipeActifSerializer(many=True, read_only=True)
    libelle = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = Medicament
        fields = ["id", "nom", "din", "forme", "dosage", "libelle", "principes_actifs"]


LECTEURS = ("prescriptions.lire", "allergies.lire", "stocks.lire")


class PrincipeActifVue(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = PrincipeActif.objects.all()
    serializer_class = PrincipeActifSerializer
    pagination_class = None
    permissions_par_action = {"list": LECTEURS}


class MedicamentVue(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = MedicamentSerializer
    pagination_class = None
    permissions_par_action = {"list": LECTEURS}

    def get_queryset(self):
        qs = Medicament.objects.filter(actif=True).prefetch_related("principes_actifs")
        if q := self.request.query_params.get("q"):
            qs = qs.filter(nom__icontains=q)
        return qs
