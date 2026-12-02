"""
Génère un jeu de données de démonstration ENTIÈREMENT FICTIF (section 5.5).

    python manage.py charger_demo            # ne fait rien si déjà chargé
    python manage.py charger_demo --force    # recharge par-dessus (dev seulement)

Les comptes de démonstration correspondent à ceux déclarés dans Keycloak
(infra/keycloak/saint-charles-realm.json). Au premier login, le compte
Keycloak est relié au compte local par le nom d'utilisateur.

Le générateur est initialisé avec une graine fixe : chaque membre de
l'équipe obtient exactement les mêmes données.
"""
import random
from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from faker import Faker

from apps.admissions.models import Admission
from apps.comptes.models import Role, Utilisateur
from apps.conformite.models import IncidentConfidentialite, PolitiqueConservation
from apps.dme.models import Allergie, Antecedent, Diagnostic, NoteClinique, Prescription, ResultatExamen, SigneVital
from apps.etablissement.models import Lit, Service
from apps.patients.models import Patient
from apps.portail.models import ConsentementEvenement, DemandeDroit
from apps.referentiel.models import Medicament, PrincipeActif
from apps.rendezvous.models import PlageDisponibilite, RendezVous
from apps.stocks import services as stk
from apps.stocks.models import Article

SERVICES = [("URG", "Urgence", 12), ("MED", "Médecine interne", 16), ("CHIR", "Chirurgie", 12),
            ("PED", "Pédiatrie", 8), ("SI", "Soins intensifs", 6)]

# (nom d'utilisateur, prénom, nom, rôle, service)
COMPTES = [
    ("admin.ti", "Alex", "Bouchard", Role.ADMIN_TI, None),
    ("admission", "Sophie", "Côté", Role.ADMISSION, None),
    ("dr.martin", "Julien", "Martin", Role.MEDECIN, "MED"),
    ("dre.lefebvre", "Claire", "Lefebvre", Role.MEDECIN, "CHIR"),
    ("inf.roy", "Mélanie", "Roy", Role.INFIRMIER, "MED"),
    ("stocks", "Karim", "Haddad", Role.STOCKS, None),
    ("direction", "Hélène", "Pelletier", Role.DIRECTION, None),
    ("rprp", "Nadia", "Girard", Role.RPRP, None),
    ("patient.tremblay", "Marie", "Tremblay", Role.PATIENT, None),
]

# (principe actif, classe, [(nom commercial, forme, dosage)], seuil)
CATALOGUE = [
    ("amoxicilline", "pénicillines", [("Amoxicilline", "capsule", "500 mg")], 40),
    ("pénicilline V", "pénicillines", [("Pénicilline V", "comprimé", "300 mg")], 20),
    ("céfazoline", "céphalosporines", [("Céfazoline", "fiole injectable", "1 g")], 15),
    ("acétaminophène", "analgésiques", [("Acétaminophène", "comprimé", "500 mg")], 100),
    ("ibuprofène", "AINS", [("Ibuprofène", "comprimé", "400 mg")], 60),
    ("morphine", "opioïdes", [("Morphine", "ampoule injectable", "10 mg/mL")], 20),
    ("héparine", "anticoagulants", [("Héparine", "fiole injectable", "5000 UI/mL")], 25),
    ("salbutamol", "bronchodilatateurs", [("Salbutamol", "inhalateur", "100 mcg")], 10),
    ("metformine", "antidiabétiques", [("Metformine", "comprimé", "500 mg")], 50),
    ("furosémide", "diurétiques", [("Furosémide", "comprimé", "40 mg")], 30),
    ("sulfaméthoxazole", "sulfamidés", [("Sulfaméthoxazole-triméthoprime", "comprimé", "800/160 mg")], 20),
]
MATERIEL = [("Gants nitrile (boîte de 100)", "boîte", 20), ("Seringue 10 mL", "unité", 200),
            ("Cathéter IV 20G", "unité", 50), ("Masque N95", "unité", 100)]

DIAGNOSTICS = [("J18.9", "Pneumonie, sans précision"), ("I50.9", "Insuffisance cardiaque"),
               ("K35.8", "Appendicite aiguë"), ("E11.9", "Diabète de type 2"), ("S72.0", "Fracture du col du fémur"),
               ("N39.0", "Infection urinaire"), ("J44.1", "MPOC avec exacerbation aiguë"),
               ("I21.9", "Infarctus aigu du myocarde")]
EXAMENS = [("Hémoglobine", "g/L", "120-160", 95, 165), ("Leucocytes", "10^9/L", "4,0-11,0", 3, 18),
           ("Créatinine", "µmol/L", "50-110", 45, 180), ("Glucose", "mmol/L", "4,0-7,8", 3.5, 14),
           ("Potassium", "mmol/L", "3,5-5,0", 3.0, 5.8)]


class Command(BaseCommand):
    help = "Charge des données de démonstration FICTIVES et les comptes de démonstration."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--patients", type=int, default=80)

    @transaction.atomic
    def handle(self, *args, force=False, patients=80, **options):
        if Service.objects.exists() and not force:
            self.stdout.write("Données déjà présentes : rien à faire (utilisez --force pour recharger).")
            return
        self.fake = Faker("fr_CA")
        Faker.seed(2026)
        random.seed(2026)
        self.maintenant = timezone.now()

        services = self.creer_services()
        comptes = self.creer_comptes(services)
        self.agent = comptes["admission"]
        self.medecins = [comptes["dr.martin"], comptes["dre.lefebvre"]]
        self.infirmier = comptes["inf.roy"]
        medicaments = self.creer_catalogue(comptes["stocks"])
        liste = self.creer_patients(patients, comptes["patient.tremblay"])
        self.creer_sejours(liste, services, medicaments)
        self.creer_rendez_vous(liste)
        self.creer_conformite(liste, comptes["rprp"])
        self.stdout.write(self.style.SUCCESS(
            f"Données fictives chargées : {len(liste)} patients, {Lit.objects.count()} lits, "
            f"{Admission.objects.filter(date_conge__isnull=True).count()} admissions en cours."))

    # ------------------------------------------------------------------------------------------
    def creer_services(self):
        services = {}
        for code, nom, nb in SERVICES:
            s = Service.objects.create(code=code, nom=nom)
            Lit.objects.bulk_create(Lit(service=s, numero=f"{code}-{i:02d}") for i in range(1, nb + 1))
            services[code] = s
        Lit.objects.filter(numero="MED-16").update(en_service=False)     # un lit en désinfection
        return services

    def creer_comptes(self, services):
        comptes = {}
        for nom_utilisateur, prenom, nom, role, service in COMPTES:
            u, _ = Utilisateur.objects.get_or_create(username=nom_utilisateur)
            u.first_name, u.last_name = prenom, nom
            u.email = f"{nom_utilisateur}@saint-charles.example"
            u.service = services.get(service) if service else None
            u.set_unusable_password()               # le mot de passe est dans Keycloak
            u.save()
            u.definir_roles([role])
            comptes[nom_utilisateur] = u
        return comptes

    def creer_catalogue(self, gestionnaire):
        medicaments = []
        for principe, classe, produits, seuil in CATALOGUE:
            pa = PrincipeActif.objects.create(nom=principe, classe=classe)
            for nom, forme, dosage in produits:
                m = Medicament.objects.create(nom=nom, forme=forme, dosage=dosage,
                                              din=f"{random.randint(10_000_000, 99_999_999)}")
                m.principes_actifs.add(pa)
                medicaments.append(m)
                article = Article.objects.create(type="medicament", nom=f"{nom} {dosage}", medicament=m,
                                                 unite=forme.split()[0], seuil_alerte=seuil)
                for n in range(random.randint(1, 3)):
                    qte = random.randint(seuil // 2, seuil * 4)
                    stk.recevoir(gestionnaire, article, f"{principe[:3].upper()}-{2026}{n:02d}", qte,
                                 date.today() + timedelta(days=random.randint(20, 500)))
        for nom, unite, seuil in MATERIEL:
            article = Article.objects.create(type="materiel", nom=nom, unite=unite, seuil_alerte=seuil)
            stk.recevoir(gestionnaire, article, f"MAT-{random.randint(1000, 9999)}",
                         random.randint(seuil // 2, seuil * 3))
        return medicaments

    def nam(self, nom, prenom, naissance):
        """NAM FICTIF au format québécois (4 lettres + AAMMJJ + 2 chiffres)."""
        lettres = (nom.upper().replace(" ", "").replace("-", "") + "XXX")[:3] + prenom[0].upper()
        lettres = lettres.translate(str.maketrans("ÉÈÊËÀÂÎÏÔÛÙÇ", "EEEEAAIIOUUC"))
        return f"{lettres}{naissance:%y%m%d}{random.randint(10, 99)}"

    def creer_patients(self, nombre, compte_demo):
        patients = []
        for i in range(nombre):
            if i == 0:
                prenom, nom, naissance, sexe = "Marie", "Tremblay", date(1968, 3, 14), "F"
            else:
                sexe = random.choice("FM")
                prenom = self.fake.first_name_female() if sexe == "F" else self.fake.first_name_male()
                nom = self.fake.last_name()
                naissance = self.fake.date_of_birth(minimum_age=1, maximum_age=95)
            p = Patient(cree_par=self.agent, nom=nom, prenom=prenom, date_naissance=naissance, sexe=sexe,
                        nam=self.nam(nom, prenom, naissance),
                        courriel=f"{prenom}.{nom}.{i}@exemple.test".lower().replace(" ", ""),
                        telephone=f"819-555-{random.randint(1000, 9999)}")
            if i == 0:
                p.compte = compte_demo
            p.save()
            patients.append(p)
        return patients

    def creer_sejours(self, patients, services, medicaments):
        lits_libres = {code: list(Lit.objects.filter(service=s, en_service=True)) for code, s in services.items()}
        principes = list(PrincipeActif.objects.all())
        # 1) Séjours TERMINÉS des 30 derniers jours : alimentent les indicateurs (délais d'admission).
        for p in random.sample(patients[1:], 25):
            arrivee = self.maintenant - timedelta(days=random.randint(5, 30), hours=random.randint(0, 23))
            a = Admission.objects.create(cree_par=self.agent, patient=p, motif=random.choice(DIAGNOSTICS)[1],
                                         arrivee_le=arrivee)
            lit = random.choice(lits_libres[random.choice(list(services))])
            debut = arrivee + timedelta(minutes=random.randint(20, 400))
            a.affectations.create(cree_par=self.agent, lit=lit, debut=debut, fin=debut + timedelta(days=3))
            a.date_conge, a.conge_par = debut + timedelta(days=3), self.agent
            a.save()

        # 2) Séjours EN COURS : environ 70 % des lits occupés.
        hospitalises = [patients[0]] + [p for p in patients[1:] if not p.admissions.filter(date_conge__isnull=True)]
        hospitalises = hospitalises[:40]
        for i, p in enumerate(hospitalises):
            code = "MED" if i < 12 else random.choice(list(services))
            if not lits_libres[code]:
                continue
            lit = lits_libres[code].pop(random.randrange(len(lits_libres[code])))
            arrivee = self.maintenant - timedelta(days=random.randint(0, 6), hours=random.randint(1, 20))
            a = Admission.objects.create(cree_par=self.agent, patient=p, motif=random.choice(DIAGNOSTICS)[1],
                                         arrivee_le=arrivee)
            a.affectations.create(cree_par=self.agent, lit=lit,
                                  debut=arrivee + timedelta(minutes=random.randint(15, 360)))
            self.creer_dossier(p, a, medicaments, principes)

    def creer_dossier(self, p, admission, medicaments, principes):
        medecin = self.medecins[0] if admission.affectations.first().lit.service.code == "MED" else self.medecins[1]
        if random.random() < 0.35 or p.nom == "Tremblay":
            pa = PrincipeActif.objects.get(nom="pénicilline V") if p.nom == "Tremblay" else random.choice(principes)
            Allergie.objects.create(cree_par=self.infirmier, patient=p, principe_actif=pa,
                                    severite=random.choice(["legere", "moderee", "grave"]), reaction="Urticaire")
        Antecedent.objects.create(cree_par=medecin, patient=p, type="medical",
                                  description=random.choice(["Hypertension", "Asthme", "Hypothyroïdie", "Aucun"]))
        code, libelle = random.choice(DIAGNOSTICS)
        Diagnostic.objects.create(cree_par=medecin, patient=p, admission=admission, code_cim10=code, libelle=libelle,
                                  statut="confirme")
        NoteClinique.objects.create(cree_par=medecin, patient=p, admission=admission, type="admission",
                                    contenu=f"Admis pour {libelle.lower()}. État général stable. Plan : surveillance, "
                                            "bilan sanguin, réévaluation demain.",
                                    statut="signee", signee_le=admission.arrivee_le + timedelta(hours=2),
                                    signee_par=medecin)
        for h in range(0, 48, 8):
            SigneVital.objects.create(cree_par=self.infirmier, patient=p, admission=admission,
                                      mesure_le=admission.arrivee_le + timedelta(hours=h),
                                      temperature_c=round(random.uniform(36.4, 38.6), 1),
                                      frequence_cardiaque=random.randint(58, 112),
                                      tension_systolique=random.randint(100, 160),
                                      tension_diastolique=random.randint(60, 95),
                                      saturation_o2=random.randint(91, 100), douleur=random.randint(0, 7))
        # Prescriptions sans conflit d'allergie (le jeu de démo reste cohérent).
        allergiques = set(Allergie.objects.filter(patient=p).values_list("principe_actif__classe", flat=True))
        possibles = [m for m in medicaments if not {pa.classe for pa in m.principes_actifs.all()} & allergiques]
        for m in random.sample(possibles, 2):
            Prescription.objects.create(cree_par=medecin, patient=p, admission=admission, medicament=m,
                                        dose=m.dosage, voie="orale" if m.forme in ("comprimé", "capsule") else "IV",
                                        frequence=random.choice(["die", "bid", "q6h", "q8h"]),
                                        debut=admission.arrivee_le + timedelta(hours=3))
        for nom, unite, ref, mini, maxi in random.sample(EXAMENS, 3):
            publie = random.random() < 0.5 or p.nom == "Tremblay"
            ResultatExamen.objects.create(
                cree_par=medecin, patient=p, admission=admission, type_examen=nom, unite=unite, valeurs_reference=ref,
                valeur=str(round(random.uniform(mini, maxi), 1)), preleve_le=admission.arrivee_le + timedelta(hours=4),
                publie_au_patient=publie, publie_le=self.maintenant if publie else None,
                publie_par=medecin if publie else None)

    def creer_rendez_vous(self, patients):
        tz = timezone.get_current_timezone()
        for jour in range(0, 21):
            d = date.today() + timedelta(days=jour)
            if d.weekday() >= 5:
                continue
            for medecin in self.medecins:
                debut = timezone.make_aware(datetime.combine(d, time(9, 0)), tz)
                PlageDisponibilite.objects.create(medecin=medecin, debut=debut, fin=debut + timedelta(hours=3))
                for creneau in random.sample(range(6), 2):
                    t = debut + timedelta(minutes=30 * creneau)
                    if t <= self.maintenant:
                        continue
                    RendezVous.objects.create(cree_par=self.agent, patient=random.choice(patients[1:]),
                                              medecin=medecin, debut=t, fin=t + timedelta(minutes=30),
                                              type=random.choice(["presentiel", "virtuel"]), motif="Suivi")
        # Un rendez-vous virtuel pour Marie Tremblay, dans quelques jours.
        prochain = PlageDisponibilite.objects.filter(medecin=self.medecins[0], debut__gt=self.maintenant).first()
        t = prochain.fin - timedelta(minutes=30)
        if not RendezVous.objects.filter(medecin=self.medecins[0], debut=t).exists():
            RendezVous.objects.create(cree_par=self.agent, patient=patients[0], medecin=self.medecins[0], debut=t,
                                      fin=prochain.fin, type="virtuel", motif="Suivi post-hospitalisation")

    def creer_conformite(self, patients, rprp):
        for p in random.sample(patients, 30):
            ConsentementEvenement.objects.create(patient=p, cree_par=self.agent, finalite="rappels_courriel",
                                                 accorde=True, mode="papier")
        DemandeDroit.objects.create(patient=patients[3], cree_par=self.agent, type="acces",
                                    description="Copie de mon dossier de l'hospitalisation de septembre.")
        IncidentConfidentialite.objects.create(
            cree_par=rprp, detecte_le=self.maintenant - timedelta(days=12),
            description="Courriel de rappel envoyé à une mauvaise adresse (exercice fictif).",
            renseignements_vises="Date et heure d'un rendez-vous", nb_personnes_visees=1,
            risque_prejudice_serieux=False, mesures_prises="Validation de l'adresse à l'inscription.",
            clos_le=self.maintenant - timedelta(days=10))
        for type_donnee, annees, action, justification in [
            ("dossier_clinique", 10, "destruction", "Durée minimale de conservation du dossier d'usager (à valider "
                                                    "avec les archives de l'établissement)."),
            ("journal_audit", 10, "destruction", "Aligné sur le dossier clinique : preuve des accès."),
            ("rendez_vous", 2, "anonymisation", "Statistiques d'achalandage seulement."),
            ("demande_droit", 5, "destruction", "Preuve du respect des délais (Loi 25)."),
            ("mouvement_stock", 7, "destruction", "Exigences comptables ; aucune donnée personnelle."),
        ]:
            PolitiqueConservation.objects.create(type_donnee=type_donnee, duree_annees=annees, action=action,
                                                 justification=justification)
