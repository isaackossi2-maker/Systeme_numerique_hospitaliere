"""
Routes de l'API. Préfixe /api/ ; documentation OpenAPI 3 sur /api/docs/.
"""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter, SimpleRouter

from apps.admissions.views import AdmissionVue, LitVue, ServiceVue
from apps.audit.views import AccesUrgenceVue, EvenementAuditVue
from apps.commun.securite import pret, sante
from apps.comptes.views import CompteVue, moi
from apps.conformite.views import IncidentVue, PolitiqueVue
from apps.dme import views as dme
from apps.patients.views import PatientVue
from apps.portail import inscription
from apps.portail import views as portail
from apps.referentiel.views import MedicamentVue, PrincipeActifVue
from apps.rendezvous.views import PlageVue, RendezVousVue, creneaux, teleconsultation
from apps.stocks.views import AlerteVue, ArticleVue, MouvementVue
from apps.tableau.views import export_csv, tableau

routeur = DefaultRouter() if settings.DEBUG else SimpleRouter()
routeur.register("patients", PatientVue, basename="patient")
routeur.register("services", ServiceVue, basename="service")
routeur.register("lits", LitVue, basename="lit")
routeur.register("admissions", AdmissionVue, basename="admission")
routeur.register("medicaments", MedicamentVue, basename="medicament")
routeur.register("principes-actifs", PrincipeActifVue, basename="principe-actif")
routeur.register("stocks/articles", ArticleVue, basename="article")
routeur.register("stocks/mouvements", MouvementVue, basename="mouvement")
routeur.register("stocks/alertes", AlerteVue, basename="alerte")
routeur.register("rendezvous", RendezVousVue, basename="rendezvous")
routeur.register("plages", PlageVue, basename="plage")
routeur.register("bris-de-verre", AccesUrgenceVue, basename="bris-de-verre")
routeur.register("audit/evenements", EvenementAuditVue, basename="evenement-audit")
routeur.register("comptes", CompteVue, basename="compte")
routeur.register("conformite/demandes", portail.DemandeTraitementVue, basename="demande-traitement")
routeur.register("conformite/incidents", IncidentVue, basename="incident")
routeur.register("conformite/conservation", PolitiqueVue, basename="conservation")
routeur.register("portail/rendezvous", portail.RendezVousPortailVue, basename="portail-rendezvous")
routeur.register("portail/resultats", portail.ResultatPortailVue, basename="portail-resultat")
routeur.register("portail/consentements", portail.ConsentementPortailVue, basename="portail-consentement")
routeur.register("portail/demandes", portail.DemandePortailVue, basename="portail-demande")

# DME : routes imbriquées sous le patient  ->  /api/patients/<uuid>/notes/...
dossier = SimpleRouter()
dossier.register("antecedents", dme.AntecedentVue, basename="antecedent")
dossier.register("allergies", dme.AllergieVue, basename="allergie")
dossier.register("diagnostics", dme.DiagnosticVue, basename="diagnostic")
dossier.register("notes", dme.NoteCliniqueVue, basename="note")
dossier.register("signes-vitaux", dme.SigneVitalVue, basename="signe-vital")
dossier.register("soins", dme.SoinInfirmierVue, basename="soin")
dossier.register("prescriptions", dme.PrescriptionVue, basename="prescription")
dossier.register("resultats", dme.ResultatExamenVue, basename="resultat")
dossier.register("consentements", portail.ConsentementPersonnelVue, basename="consentement-personnel")

api = [
    path("moi/", moi, name="moi"),
    path("creneaux/", creneaux, name="creneaux"),
    path("teleconsultation/<str:jeton>/", teleconsultation, name="teleconsultation"),
    path("portail/profil/", portail.profil, name="portail-profil"),
    path("portail/acces/", portail.acces_a_mon_dossier, name="portail-acces"),
    path("portail/export/", portail.export_portabilite, name="portail-export"),
    path("inscription/activer/", inscription.activer_avec_code, name="inscription-activer"),
    path("inscription/nouveau-dossier/", inscription.creer_dossier, name="inscription-nouveau-dossier"),
    path("tableau/", tableau, name="tableau"),
    path("tableau/export.csv", export_csv, name="tableau-export"),
    path("patients/<uuid:patient_pk>/", include(dossier.urls)),
    path("", include(routeur.urls)),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

urlpatterns = [
    path("health", sante),
    path("ready", pret),
    path("api/", include(api)),
]

if settings.DEBUG:
    # L'admin Django : outil de développement seulement. En production, il
    # contournerait le journal d'audit et la matrice des permissions.
    urlpatterns.append(path("admin/", admin.site.urls))
