"""Tableau de bord : agrégats seulement, filtres, export CSV (section 3.7)."""
import json

from apps.comptes.models import Role

DIR = Role.DIRECTION.value


def test_indicateurs(monde, client):
    d = client(monde.u[DIR]).get("/api/tableau/").data
    med = next(s for s in d["occupation_lits"]["par_service"] if s["service"] == "Médecine interne")
    assert (med["lits_disponibles"], med["lits_occupes"], med["taux"]) == (2, 1, 50.0)
    assert d["delais_admission"]["admissions"] == 1
    assert d["portail"]["patients_inscrits"] == 1
    assert d["adoption"]["admissions_saisies"] == 1


def test_aucune_donnee_nominative(monde, client):
    """Section 3.7 : le texte complet de la réponse ne contient aucun nom, NAM ni identifiant de patient."""
    texte = json.dumps(client(monde.u[DIR]).get("/api/tableau/").data, default=str)
    for interdit in ("Tremblay", "Gagnon", monde.patient.nam, str(monde.patient.pk)):
        assert interdit not in texte


def test_filtre_par_service_et_periode(monde, client):
    d = client(monde.u[DIR]).get(f"/api/tableau/?service={monde.chir.pk}&debut=2026-01-01&fin=2026-12-31").data
    assert [s["service"] for s in d["occupation_lits"]["par_service"]] == ["Chirurgie"]
    assert client(monde.u[DIR]).get("/api/tableau/?debut=hier").status_code == 400


def test_export_csv(monde, client):
    r = client(monde.u[DIR]).get("/api/tableau/export.csv")
    contenu = r.content.decode("utf-8-sig")
    assert r["Content-Type"].startswith("text/csv")
    assert "taux_occupation_pct;Médecine interne;50.0" in contenu
    assert "Tremblay" not in contenu
