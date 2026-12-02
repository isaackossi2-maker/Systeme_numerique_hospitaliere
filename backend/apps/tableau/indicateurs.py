"""
Indicateurs SMART du tableau de bord (sections 1 et 3.7).

Règle absolue : on ne renvoie QUE des agrégats (comptes, taux, médianes),
jamais de nom, d'identifiant de patient ni de détail clinique. Les calculs
se font en SQL (COUNT, AVG, percentile_cont) : les lignes nominatives ne
quittent même pas la base.
"""
from datetime import datetime, time, timedelta

from django.db import connection
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from apps.admissions.models import Admission, AffectationLit
from apps.audit.models import EvenementAudit
from apps.comptes.models import Role
from apps.dme.models import Prescription
from apps.etablissement.models import Lit, Service
from apps.patients.models import Patient
from apps.rendezvous.models import RendezVous
from apps.stocks.models import AlerteStock, Article


def periode(debut=None, fin=None):
    tz = timezone.get_current_timezone()
    fin = fin or timezone.localdate()
    debut = debut or fin - timedelta(days=30)
    return (timezone.make_aware(datetime.combine(debut, time.min), tz),
            timezone.make_aware(datetime.combine(fin, time.max), tz))


def occupation_lits(service_id=None):
    """Taux d'occupation EN TEMPS RÉEL, par service."""
    services = Service.objects.filter(actif=True)
    if service_id:
        services = services.filter(pk=service_id)
    lignes = []
    for s in services.annotate(
        lits_disponibles=Count("lits", filter=Q(lits__en_service=True), distinct=True),
        lits_occupes=Count("lits__affectations", filter=Q(lits__affectations__fin__isnull=True,
                                                          lits__en_service=True), distinct=True),
    ):
        taux = round(100 * s.lits_occupes / s.lits_disponibles, 1) if s.lits_disponibles else 0.0
        lignes.append({"service": s.nom, "lits_disponibles": s.lits_disponibles, "lits_occupes": s.lits_occupes,
                       "taux": taux})
    total_dispo = sum(ligne["lits_disponibles"] for ligne in lignes)
    total_occ = sum(ligne["lits_occupes"] for ligne in lignes)
    return {"par_service": lignes, "taux_global": round(100 * total_occ / total_dispo, 1) if total_dispo else 0.0}


def delais_admission(debut, fin, service_id=None):
    """
    Délai = première attribution de lit - arrivée, en minutes. Médiane et
    90e centile calculés par PostgreSQL (percentile_cont).
    """
    filtre_service = "AND l.service_id = %s" if service_id else ""
    params = [debut, fin] + ([service_id] if service_id else [])
    sql = f"""
        WITH premiere AS (
            SELECT a.id, a.arrivee_le, MIN(af.debut) AS premier_lit
            FROM admissions_admission a
            JOIN admissions_affectationlit af ON af.admission_id = a.id
            JOIN etablissement_lit l ON l.id = af.lit_id
            WHERE a.arrivee_le BETWEEN %s AND %s {filtre_service}
            GROUP BY a.id, a.arrivee_le
        )
        SELECT COUNT(*),
               percentile_cont(0.5) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM premier_lit - arrivee_le) / 60),
               percentile_cont(0.9) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM premier_lit - arrivee_le) / 60)
        FROM premiere
    """  # noqa: S608 (seuls des marqueurs %s variables ; aucune donnée utilisateur dans le texte SQL)
    with connection.cursor() as c:
        c.execute(sql, params)
        n, mediane, p90 = c.fetchone()
    return {"admissions": n, "mediane_minutes": round(mediane or 0, 1), "p90_minutes": round(p90 or 0, 1)}


def ruptures_stock(debut, fin):
    sous_seuil = [
        {"article": a.nom, "quantite": a.total or 0, "seuil": a.seuil_alerte}
        for a in Article.objects.annotate(total=Sum("lots__quantite"))
        if (a.total or 0) <= a.seuil_alerte
    ]
    alertes = AlerteStock.objects.filter(cree_le__range=(debut, fin))
    durees = [
        ((al.resolue_le or timezone.now()) - al.cree_le).total_seconds() / 3600 for al in alertes
    ]
    return {
        "articles_sous_seuil": len(sous_seuil),
        "detail_sous_seuil": sous_seuil,     # des articles, pas des patients : ce n'est pas nominatif
        "alertes_periode": len(durees),
        "duree_moyenne_heures": round(sum(durees) / len(durees), 1) if durees else 0.0,
    }


def adoption(debut, fin):
    actifs = (EvenementAudit.objects.filter(horodatage__range=(debut, fin), utilisateur__isnull=False)
              .values("utilisateur").distinct())
    par_role = {}
    for role in Role:
        par_role[role.value] = actifs.filter(utilisateur__groups__name=role.value).count()
    return {
        "utilisateurs_actifs_par_role": par_role,
        "admissions_saisies": Admission.objects.filter(arrivee_le__range=(debut, fin)).count(),
        "prescriptions_saisies": Prescription.objects.filter(cree_le__range=(debut, fin)).count(),
    }


def portail(debut, fin):
    rdv = RendezVous.objects.filter(cree_le__range=(debut, fin))
    return {
        "patients_inscrits": Patient.objects.filter(compte__isnull=False).count(),
        "rendez_vous_pris_en_ligne": rdv.filter(cree_par=F("patient__compte")).count(),
        "teleconsultations_realisees": RendezVous.objects.filter(
            type=RendezVous.Type.VIRTUEL, statut=RendezVous.Statut.TERMINE, debut__range=(debut, fin)).count(),
    }


def tous(debut, fin, service_id=None, stocks_seulement=False):
    if stocks_seulement:
        return {"ruptures_stock": ruptures_stock(debut, fin)}
    return {
        "periode": {"debut": debut.date().isoformat(), "fin": fin.date().isoformat()},
        "occupation_lits": occupation_lits(service_id),
        "delais_admission": delais_admission(debut, fin, service_id),
        "ruptures_stock": ruptures_stock(debut, fin),
        "adoption": adoption(debut, fin),
        "portail": portail(debut, fin),
        "lits_total": Lit.objects.filter(en_service=True).count(),
        "affectations_actives": AffectationLit.objects.filter(fin__isnull=True).count(),
    }
