import csv
from datetime import date

from django.core.cache import cache
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.audit.models import EvenementAudit
from apps.commun.journal import journaliser
from apps.commun.permissions import PermissionMatrice, a_permission
from apps.tableau import indicateurs


def _parametres(request):
    p = request.query_params
    try:
        debut = date.fromisoformat(p["debut"]) if p.get("debut") else None
        fin = date.fromisoformat(p["fin"]) if p.get("fin") else None
    except ValueError as exc:
        raise ValidationError("Dates au format AAAA-MM-JJ.") from exc
    service = int(p["service"]) if p.get("service", "").isdigit() else None
    stocks_seulement = not a_permission(request.user, "tableau.complet")
    return *indicateurs.periode(debut, fin), service, stocks_seulement


@api_view(["GET"])
@permission_classes([PermissionMatrice])
def tableau(request):
    debut, fin, service, stocks_seulement = _parametres(request)
    # Cache Redis de 60 s : le tableau est consulté souvent et coûte quelques requêtes agrégées.
    cle = f"tableau:{debut.date()}:{fin.date()}:{service}:{stocks_seulement}"
    donnees = cache.get(cle)
    if donnees is None:
        donnees = indicateurs.tous(debut, fin, service, stocks_seulement)
        cache.set(cle, donnees, 60)
    return Response(donnees)


tableau.cls.permissions_par_action = {"get": ("tableau.complet", "tableau.stocks")}


@api_view(["GET"])
@permission_classes([PermissionMatrice])
def export_csv(request):
    debut, fin, service, stocks_seulement = _parametres(request)
    d = indicateurs.tous(debut, fin, service, stocks_seulement)
    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = f'attachment; filename="indicateurs_{debut.date()}_{fin.date()}.csv"'
    reponse.write("﻿")   # BOM : Excel ouvre correctement les accents
    w = csv.writer(reponse, delimiter=";")
    w.writerow(["indicateur", "dimension", "valeur"])
    rs = d["ruptures_stock"]
    w.writerow(["articles_sous_seuil", "", rs["articles_sous_seuil"]])
    w.writerow(["alertes_stock_periode", "", rs["alertes_periode"]])
    w.writerow(["duree_moyenne_rupture_heures", "", rs["duree_moyenne_heures"]])
    if not stocks_seulement:
        for ligne in d["occupation_lits"]["par_service"]:
            w.writerow(["taux_occupation_pct", ligne["service"], ligne["taux"]])
        w.writerow(["taux_occupation_pct", "global", d["occupation_lits"]["taux_global"]])
        da = d["delais_admission"]
        w.writerow(["delai_admission_mediane_min", "", da["mediane_minutes"]])
        w.writerow(["delai_admission_p90_min", "", da["p90_minutes"]])
        for role, n in d["adoption"]["utilisateurs_actifs_par_role"].items():
            w.writerow(["utilisateurs_actifs", role, n])
        w.writerow(["admissions_saisies", "", d["adoption"]["admissions_saisies"]])
        w.writerow(["prescriptions_saisies", "", d["adoption"]["prescriptions_saisies"]])
        for k, v in d["portail"].items():
            w.writerow([k, "", v])
    journaliser(request, EvenementAudit.Action.EXPORT, "tableau.Indicateurs", debut=str(debut.date()),
                fin=str(fin.date()))
    return reponse


export_csv.cls.permissions_par_action = {"get": ("tableau.complet", "tableau.stocks")}
