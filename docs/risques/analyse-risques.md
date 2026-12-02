# Analyse de risques et de conformité

## 1. Registre des risques

Échelle : probabilité (P) et impact (I) de 1 (faible) à 5 (très élevé). Criticité = P × I. La colonne « résiduel » donne la criticité après les mesures.

| # | Risque | P | I | Crit. | Mesures en place | Résiduel |
|---|---|:-:|:-:|:-:|---|:-:|
| R1 | Accès d'un employé à un dossier hors de ses fonctions (curiosité) | 4 | 4 | 16 | Lien de soins obligatoire ; bris de verre justifié, limité dans le temps, révisé chaque semaine ; journal visible par le patient | 4 |
| R2 | Contrôle d'accès défaillant dans l'API (IDOR, rôle mal vérifié) | 3 | 5 | 15 | Refus par défaut ; matrice testée pour 37 permissions × 8 rôles ; portail sans identifiant dans l'URL ; 100 % de couverture sur les règles d'accès | 3 |
| R3 | Vol de la base ou d'une sauvegarde | 2 | 5 | 10 | Chiffrement des volumes et des sauvegardes ; NAM, notes et historique chiffrés en AES-256-GCM, clés hors de la base (Vault) | 2 |
| R4 | Vol d'identifiants d'un clinicien (hameçonnage) | 4 | 4 | 16 | 2FA TOTP obligatoire pour le personnel ; verrouillage après 5 échecs ; sessions de 15 min ; jetons d'accès de 5 min | 4 |
| R5 | Injection SQL ou XSS | 2 | 5 | 10 | ORM paramétré ; React échappe le texte ; CSP stricte (`script-src 'self'`) ; CodeQL et ZAP dans le pipeline | 2 |
| R6 | Double attribution d'un lit ou d'un créneau | 3 | 3 | 9 | Contraintes unique partielle et d'exclusion ; verrou ; test de concurrence réel | 1 |
| R7 | Erreur de médication (allergie ignorée) | 3 | 5 | 15 | Alerte par principe actif et par classe ; dérogation justifiée, tracée | 5 |
| R8 | Falsification du journal d'audit ou d'une note signée | 2 | 5 | 10 | Ajout seulement en Python et en SQL (déclencheurs) ; export WORM | 2 |
| R9 | Rançongiciel | 3 | 5 | 15 | Sauvegardes chiffrées et immuables, 2e région ; PITR ; restauration testée chaque trimestre ; mode dégradé papier | 6 |
| R10 | Secret divulgué dans Git | 3 | 4 | 12 | `.env` ignoré ; recherche de secrets (gitleaks) à chaque PR ; secrets dans Vault ; rotation | 3 |
| R11 | Dépendance vulnérable | 4 | 3 | 12 | Dependabot ; pip-audit, npm audit, Trivy à chaque PR ; versions fixées | 4 |
| R12 | Transfert de données hors du Québec / du Canada | 2 | 4 | 8 | Hébergement au Canada (voir exploitation) ; chaque service tiers vérifié ; courriels sans renseignement clinique | 2 |
| R13 | Indisponibilité (panne d'un nœud ou d'une zone) | 3 | 4 | 12 | 3 nœuds multizones ; HPA ; PDB ; PostgreSQL répliqué ; sondes | 3 |
| R14 | Fuite par courriel de rappel lu par un tiers | 3 | 3 | 9 | Aucun motif, service ni médecin dans le message ; envoi seulement avec consentement | 2 |
| R15 | Utilisation de vraies données en développement | 2 | 5 | 10 | Données générées par script (graine fixe) ; aucune copie de la production autorisée ; environnements isolés | 2 |

## 2. Évaluation des facteurs relatifs à la vie privée (EFVP) simplifiée

| Élément | Analyse |
|---|---|
| **Projet** | Numérisation des admissions, du DME, des rendez-vous, des stocks et d'un portail patient |
| **Renseignements** | Identité, NAM, coordonnées, données cliniques (diagnostics, notes, prescriptions, résultats, signes vitaux), journaux d'accès |
| **Sensibilité** | Très élevée (renseignements de santé) |
| **Finalités** | Soins, gestion des lits et des stocks, communication avec le patient (avec consentement), indicateurs agrégés |
| **Nécessité et minimisation** | Chaque champ du modèle `Patient` est justifié dans le code ; pas de liste complète des patients sans critère de recherche ; tableau de bord sans données nominatives ; NAM masqué à l'affichage |
| **Accès** | Moindre privilège par rôle ; lien de soins ; bris de verre encadré ; Admin TI et Direction sans accès clinique |
| **Conservation** | Politique par type de donnée, configurable par le RPRP |
| **Communication à l'extérieur du Québec** | Aucune prévue. Hébergement principal au Québec (Beauharnois ou Montréal), seconde copie au Canada (Toronto). Toute exception exige une nouvelle EFVP. |
| **Services tiers** | Courriel : relais canadien, aucun renseignement clinique. Visioconférence : Jitsi auto-hébergé au Canada (l'instance publique `meet.jit.si` sert uniquement au développement, avec des données fictives). Surveillance : Prometheus, Grafana et Loki auto-hébergés. |
| **Risques résiduels** | Accès légitime mais abusif (R1) : atténué par la transparence (journal visible par le patient) et la revue hebdomadaire |
| **Conclusion** | Projet acceptable sous réserve du maintien des mesures ci-dessus et d'une réévaluation à chaque nouveau flux de données |

## 3. Correspondance Loi 25 et LPRPDE

| Exigence | Où dans l'application |
|---|---|
| Responsable de la protection des RP, coordonnées publiées | Rôle `rprp` ; coordonnées dans le portail (onglet « Mes droits ») |
| Consentement manifeste, libre, éclairé, par finalité | `ConsentementEvenement` : par finalité, version du texte, daté, retirable ; non accordé par défaut |
| Confidentialité par défaut | Résultats non publiés par défaut ; aucun rappel sans consentement ; aucune liste complète des patients |
| Droit d'accès et de rectification, délai de 30 jours | `DemandeDroit` : échéance calculée, alerte au RPRP 5 jours avant ; refus obligatoirement motivé |
| Portabilité (format technologique structuré) | Export JSON immédiat depuis le portail, journalisé |
| Transparence sur les accès | Le patient voit qui a consulté son dossier, bris de verre signalés |
| Registre des incidents ; avis à la CAI et aux personnes | `IncidentConfidentialite` : un incident à risque de préjudice sérieux ne peut être clos sans les deux avis (contrainte en base) |
| Conservation et destruction | `PolitiqueConservation` par type de donnée |
| EFVP | Section 2 ci-dessus |
| LPRPDE : mesures de sécurité adaptées à la sensibilité | Chiffrement en transit et au repos, 2FA, journalisation, tests |
| LPRPDE : responsabilité | RPRP désigné ; registre des risques ; revue des accès |

## 4. Correspondance ISO/IEC 27001 (annexe A, 2022)

| Contrôle | Mesures |
|---|---|
| 5.15 à 5.18 Contrôle d'accès, identités, authentification, droits | Keycloak (OIDC), RBAC (`MATRICE`), lien de soins, désactivation immédiate des comptes |
| 8.5 Authentification sécurisée | 2FA TOTP pour le personnel, WebAuthn possible, verrouillage, politique de mots de passe |
| 8.24 Cryptographie | TLS 1.2+, HSTS, mTLS recommandé dans le cluster ; AES-256-GCM des champs sensibles ; clés dans Vault avec rotation (`v1`, `v2`) |
| 8.15 Journalisation, 8.16 Surveillance | Journal d'audit en ajout seulement ; OpenTelemetry, Prometheus, Grafana, Loki ; alertes |
| 8.13 Sauvegarde | Sauvegardes quotidiennes + WAL continu, chiffrées, immuables, 2e région ; tests trimestriels |
| 8.8 Gestion des vulnérabilités | Dependabot, pip-audit, npm audit, Trivy, CodeQL, OWASP ZAP |
| 8.25 à 8.29 Développement sécurisé | Revue de code obligatoire, branche protégée, tests automatisés, données fictives seulement |
| 8.31 Séparation des environnements | Développement, préproduction et production isolés : secrets, bases et domaines Keycloak distincts |
| 5.23 Services infonuagiques | Fournisseur canadien, données au Canada, analyse du CLOUD Act si fournisseur américain |
| 5.24 à 5.28 Gestion des incidents | Registre des incidents, procédure d'avis, revue des bris de verre |
| 8.20 à 8.22 Sécurité des réseaux | NetworkPolicies (refus par défaut), WAF, limitation du débit |
