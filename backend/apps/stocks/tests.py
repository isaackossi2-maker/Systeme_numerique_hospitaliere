"""Stocks : lien prescription -> sortie, seuils, alertes (section 3.5)."""
from datetime import date, timedelta

from django.core import mail

from apps.comptes.models import Role
from apps.dme.models import AdministrationMedicament
from apps.stocks import services
from apps.stocks.models import AlerteStock, Lot, MouvementStock

INF, STK = Role.INFIRMIER.value, Role.STOCKS.value


def administrer(monde, client, quantite, statut="donnee"):
    return client(monde.u[INF]).post(
        f"/api/patients/{monde.patient.pk}/prescriptions/{monde.prescription.pk}/administrer/",
        {"quantite": quantite, "statut": statut}, format="json")


def test_administrer_diminue_le_stock_et_declenche_l_alerte(monde, client, django_capture_on_commit_callbacks):
    """Critère d'acceptation 3.5."""
    assert administrer(monde, client, 3).status_code == 201
    monde.lot.refresh_from_db()
    assert monde.lot.quantite == 7                                   # 10 - 3
    mvt = MouvementStock.objects.get(administration__prescription=monde.prescription)
    assert mvt.quantite == -3 and mvt.type == "sortie"
    assert not AlerteStock.objects.exists()                          # 7 > seuil de 5

    with django_capture_on_commit_callbacks(execute=True):
        administrer(monde, client, 2)                                # 5 <= seuil : alerte
    alerte = AlerteStock.objects.get()
    assert alerte.quantite_au_declenchement == 5
    assert len(mail.outbox) == 1 and "Seuil" in mail.outbox[0].subject
    assert "Tremblay" not in mail.outbox[0].body                     # aucune donnée patient

    services.recevoir(monde.u[STK], monde.article, "L-002", 50)      # réapprovisionnement
    alerte.refresh_from_db()
    assert alerte.resolue_le is not None                             # l'alerte se ferme seule


def test_stock_insuffisant_n_enregistre_rien(monde, client):
    r = administrer(monde, client, 11)
    assert r.status_code == 400 and "insuffisant" in str(r.data)
    assert not AdministrationMedicament.objects.exists()            # tout ou rien (transaction)
    monde.lot.refresh_from_db()
    assert monde.lot.quantite == 10


def test_refus_du_patient_ne_sort_pas_de_stock(monde, client):
    assert administrer(monde, client, 1, "refusee").status_code == 201
    monde.lot.refresh_from_db()
    assert monde.lot.quantite == 10


def test_sortie_peps_et_lots_perimes_ignores(monde, client):
    """Premier expiré, premier sorti ; un lot périmé n'est jamais utilisé."""
    Lot.objects.filter(pk=monde.lot.pk).update(date_peremption=date.today() + timedelta(days=200))
    perime = Lot.objects.create(article=monde.article, numero_lot="VIEUX", quantite=0,
                                date_peremption=date.today() - timedelta(days=1))
    services.enregistrer_mouvement(monde.u[STK], perime.pk, "entree", 5)
    bientot = services.recevoir(monde.u[STK], monde.article, "BIENTOT", 2, date.today() + timedelta(days=10))

    administrer(monde, client, 3)                                    # 2 du lot BIENTOT + 1 du lot L-001
    bientot.refresh_from_db()
    perime.refresh_from_db()
    monde.lot.refresh_from_db()
    assert (bientot.quantite, monde.lot.quantite, perime.quantite) == (0, 9, 5)
    assert MouvementStock.objects.filter(administration__isnull=False).count() == 2


def test_mouvements_et_ajustements(monde, client):
    gestionnaire = client(monde.u[STK])
    r = gestionnaire.post("/api/stocks/mouvements/", {"lot": monde.lot.pk, "type": "sortie", "quantite": 4,
                                                      "motif": "Transfert à l'urgence"}, format="json")
    assert r.status_code == 201 and r.data["quantite"] == -4        # une sortie est toujours négative
    r = gestionnaire.post("/api/stocks/mouvements/", {"lot": monde.lot.pk, "type": "sortie", "quantite": 100,
                                                      "motif": "Erreur"}, format="json")
    assert r.status_code == 400
    articles = gestionnaire.get("/api/stocks/articles/").data["results"]
    assert articles[0]["quantite_totale"] == 6 and articles[0]["sous_seuil"] is False
    assert gestionnaire.get("/api/stocks/articles/?sous_seuil=1").data["results"] == []
