"""DME : historisation, addenda, allergies, chiffrement, immuabilité en base (sections 3.3, 5.1)."""
import pytest
from django.db import connection, transaction
from django.db.utils import DatabaseError

from apps.audit.models import Historique
from apps.comptes.models import Role
from apps.dme.models import Allergie, NoteClinique

MED, INF = Role.MEDECIN.value, Role.INFIRMIER.value


def url(m, ressource):
    return f"/api/patients/{m.patient.pk}/{ressource}/"


def test_historique_complet_d_une_note(monde, client):
    """Critère 3.3 : brouillon modifié 2 fois, signé, puis corrigé par addenda : tout est consultable."""
    medecin = client(monde.u[MED])
    note = medecin.post(url(monde, "notes"), {"type": "evolution", "contenu": "Version 1"}, format="json").data
    base = f"{url(monde, 'notes')}{note['id']}/"
    medecin.patch(base, {"contenu": "Version 2"}, format="json")
    medecin.patch(base, {"contenu": "Version 3"}, format="json")
    assert medecin.post(f"{base}signer/").data["statut"] == "signee"

    assert medecin.patch(base, {"contenu": "Réécriture"}, format="json").status_code == 400
    medecin.post(f"{base}addenda/", {"contenu": "Correction : dose de 500 mg et non 50 mg."}, format="json")

    h = medecin.get(f"{base}historique/").data
    assert h["note"]["contenu"] == "Version 3"
    assert [m["changements"]["contenu"] for m in h["modifications"]] == [
        {"avant": "Version 1", "apres": "Version 2"}, {"avant": "Version 2", "apres": "Version 3"}]
    assert h["addenda"][0]["contenu"].startswith("Correction")


def test_seul_l_auteur_peut_modifier_son_brouillon(monde, client):
    note = NoteClinique.objects.create(cree_par=monde.u[MED], patient=monde.patient, type="evolution", contenu="x")
    from apps.admissions.services import assigner

    assigner(monde.u[Role.ADMISSION.value], monde.admission, monde.u["medecin_chir"])
    r = client(monde.u["medecin_chir"]).patch(f"{url(monde, 'notes')}{note.pk}/", {"contenu": "y"}, format="json")
    assert r.status_code == 400


def test_l_historique_est_chiffre_en_base(monde, client):
    medecin = client(monde.u[MED])
    note = medecin.post(url(monde, "notes"), {"type": "evolution", "contenu": "Secret médical A"}, format="json").data
    medecin.patch(f"{url(monde, 'notes')}{note['id']}/", {"contenu": "Secret médical B"}, format="json")
    with connection.cursor() as c:
        c.execute("SELECT changements_json FROM audit_historique")
        brut = c.fetchone()[0]
    assert "Secret" not in brut and brut.startswith("v1:")
    assert Historique.objects.get().changements["contenu"]["apres"] == "Secret médical B"


def test_nam_et_notes_chiffres_en_base(monde):
    with connection.cursor() as c:
        c.execute("SELECT nam, nam_empreinte FROM patients_patient WHERE id = %s", [monde.patient.pk])
        nam_brut, empreinte = c.fetchone()
        c.execute("SELECT contenu FROM dme_noteclinique WHERE id = %s", [monde.note.pk])
        note_brute = c.fetchone()[0]
    assert monde.patient.nam not in nam_brut and nam_brut.startswith("v1:")
    assert len(empreinte) == 64 and monde.patient.nam not in empreinte
    assert "Stable" not in note_brute
    monde.patient.refresh_from_db()
    assert monde.patient.nam.startswith("FICT")               # déchiffrement transparent


def test_postgresql_refuse_la_modification_d_une_note_signee_meme_en_sql_direct(monde):
    """Le déclencheur protège même si on contourne complètement Django."""
    with pytest.raises(DatabaseError, match="signée"), transaction.atomic(), connection.cursor() as c:
        c.execute("UPDATE dme_noteclinique SET contenu = 'pirate' WHERE id = %s", [monde.note.pk])
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as c:
        c.execute("DELETE FROM dme_noteclinique WHERE id = %s", [monde.note.pk])


def test_postgresql_refuse_la_modification_du_journal_en_sql_direct(monde, client):
    client(monde.u[MED]).get(url(monde, "notes"))
    for sql in ("UPDATE audit_evenementaudit SET action = 'x'", "DELETE FROM audit_evenementaudit"):
        with pytest.raises(DatabaseError, match="ajout seulement"), transaction.atomic(), connection.cursor() as c:
            c.execute(sql)


# --- Allergies et prescriptions --------------------------------------------------------

def test_alerte_quand_une_prescription_entre_en_conflit_avec_une_allergie(monde, client):
    Allergie.objects.create(cree_par=monde.u[INF], patient=monde.patient, principe_actif=monde.amox,
                            severite="grave", reaction="Anaphylaxie")
    medecin = client(monde.u[MED])
    rx = {"medicament": monde.medicament.pk, "dose": "500 mg", "voie": "orale", "frequence": "q8h",
          "debut": "2026-12-01T10:00:00Z"}

    assert medecin.post(f"{url(monde, 'prescriptions')}verifier/", {"medicament": monde.medicament.pk},
                        format="json").data["allergies"][0]["substance"] == "amoxicilline"

    r = medecin.post(url(monde, "prescriptions"), rx, format="json")
    assert r.status_code == 409 and r.data["code"] == "conflit_allergie"

    r = medecin.post(url(monde, "prescriptions"), {**rx, "alerte_allergie_ignoree": True}, format="json")
    assert r.status_code == 409                                    # dérogation sans justification : refus

    r = medecin.post(url(monde, "prescriptions"), {
        **rx, "alerte_allergie_ignoree": True,
        "justification_derogation": "Désensibilisation supervisée par l'allergologue."}, format="json")
    assert r.status_code == 201 and r.data["alerte_allergie_ignoree"] is True


def test_allergie_croisee_par_classe(monde, client):
    from apps.referentiel.models import PrincipeActif

    penicilline = PrincipeActif.objects.create(nom="pénicilline G", classe="pénicillines")
    Allergie.objects.create(cree_par=monde.u[INF], patient=monde.patient, principe_actif=penicilline,
                            severite="moderee")
    r = client(monde.u[MED]).post(f"{url(monde, 'prescriptions')}verifier/", {"medicament": monde.medicament.pk},
                                  format="json")
    assert r.data["allergies"][0]["classe"] == "pénicillines"


def test_allergie_refutee_ne_declenche_pas_d_alerte(monde, client):
    Allergie.objects.create(cree_par=monde.u[INF], patient=monde.patient, principe_actif=monde.amox,
                            severite="legere", statut="refutee")
    r = client(monde.u[MED]).post(f"{url(monde, 'prescriptions')}verifier/", {"medicament": monde.medicament.pk},
                                  format="json")
    assert r.data["allergies"] == []


def test_publication_d_un_resultat(monde, client):
    portail = client(monde.u[Role.PATIENT.value])
    assert portail.get("/api/portail/resultats/").data["results"] == []      # confidentialité par défaut
    client(monde.u[MED]).post(f"{url(monde, 'resultats')}{monde.resultat.pk}/publier/")
    assert portail.get("/api/portail/resultats/").data["results"][0]["type_examen"] == "Hémoglobine"


def test_signes_vitaux_valides(monde, client):
    infirmier = client(monde.u[INF])
    r = infirmier.post(url(monde, "signes-vitaux"), {"mesure_le": "2026-12-01T10:00:00Z"}, format="json")
    assert r.status_code == 400                                     # aucune mesure
    r = infirmier.post(url(monde, "signes-vitaux"), {"mesure_le": "2026-12-01T10:00:00Z",
                                                     "saturation_o2": 150}, format="json")
    assert r.status_code == 400                                     # contrainte CHECK : 150 % impossible
