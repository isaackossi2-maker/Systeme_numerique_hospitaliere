# Plateforme numérique de l'Hôpital Saint-Charles

Application web (PWA, utilisable sur téléphone et tablette) qui numérise les processus de l'hôpital : admissions et lits, dossier médical électronique, rendez-vous et télémédecine, stocks, portail patient (Loi 25) et tableau de bord de la direction.

> **Toutes les données sont fictives.** Aucune vraie donnée patient ne doit être utilisée, à aucune étape.

| Couche | Technologie |
|---|---|
| Front-end | React 18, TypeScript, Vite, MUI, TanStack Query, react-i18next (FR/EN), PWA |
| API | Django 5.2 LTS, Django REST Framework, OpenAPI 3 (drf-spectacular) |
| Données | PostgreSQL 16 (contraintes, déclencheurs, contraintes d'exclusion), chiffrement applicatif AES-256-GCM |
| Tâches | Celery + Redis (rappels, alertes de stock, échéances Loi 25) |
| Identité | Keycloak 26 (OpenID Connect, PKCE, 2FA TOTP obligatoire pour le personnel) |
| Production | Docker, Helm, Argo CD, CloudNativePG, External Secrets + Vault, GitHub Actions |

## Démarrage en une commande

Prérequis : Docker Desktop (4 Go de RAM libres) et Git.

```powershell
./scripts/generer-env.ps1      # crée .env avec des secrets aléatoires (Linux/macOS : ./scripts/generer-env.sh)
docker compose up --build      # premier démarrage : 3 à 5 minutes
```

| Service | Adresse |
|---|---|
| Application | http://localhost:5180 |
| API et documentation OpenAPI | http://localhost:8000/api/docs/ |
| Keycloak (console : `admin` / voir `.env`) | http://localhost:8080 |
| Courriels interceptés (Mailpit) | http://localhost:8025 |

Au démarrage, l'API applique les migrations puis charge les données fictives (80 patients, 54 lits, rendez-vous, stocks).

## Comptes de démonstration

Mot de passe commun : **`Demo-Hopital-2026!`**

| Compte | Rôle | Pour essayer |
|---|---|---|
| `admission` | Agent d'admission | Admettre, transférer, donner congé ; inscrire un patient (doublons) |
| `dr.martin` | Médecin (médecine interne) | Dossier de Marie Tremblay : notes, signature, addenda, alerte d'allergie |
| `dre.lefebvre` | Médecin (chirurgie) | Ouvrir un patient de médecine : **refus**, puis **bris de verre** |
| `inf.roy` | Infirmière (médecine interne) | Signes vitaux, administration d'un médicament (le stock diminue) |
| `stocks` | Gestionnaire des stocks | Réception, sorties, alertes de seuil |
| `direction` | Direction | Tableau de bord agrégé, export CSV |
| `admin.ti` | **Administrateur système (TI)** | Inviter du personnel, gérer rôles, services, 2FA et désactivations ; journal d'audit (aucun accès clinique) |
| `rprp` | Responsable de la protection des renseignements personnels | Revue des bris de verre, demandes Loi 25, incidents |
| `patient.tremblay` | Patiente | Portail : rendez-vous, résultats, consentements, accès à son dossier |

**2FA obligatoire pour le personnel** : au premier login, Keycloak demande de configurer une application TOTP (FreeOTP, Google Authenticator, Microsoft Authenticator…). Le compte patient n'en a pas besoin. En développement, Keycloak ne garde pas ses données : après `docker compose up --force-recreate keycloak`, la 2FA est à reconfigurer.

## Créer des comptes

**Personnel : invitation par l'administrateur système.** Connecté en `admin.ti` → *Comptes et rôles* → *Inviter un membre du personnel*. L'API crée le compte dans Keycloak et envoie un courriel d'invitation (visible dans Mailpit, http://localhost:8025). La personne choisit son mot de passe et configure sa 2FA. L'administrateur ne connaît jamais le mot de passe, ne peut pas modifier son propre compte, et le dernier administrateur actif ne peut pas être retiré.

**Patients : inscription libre, puis liaison au dossier.**
1. Sur la page de connexion, lien *Enregistrement* : la personne crée son compte et vérifie son courriel (Mailpit).
2. Ce compte n'a encore accès à rien. L'application propose de le relier à un dossier :
   - **dossier existant** : code d'activation remis par l'admission (*Patients* → *Code portail*), plus la date de naissance. Le code est à usage unique, valide 7 jours, limité à 5 essais par heure, et n'est stocké que sous forme d'empreinte ;
   - **nouveau patient** : il crée son dossier lui-même. C'est refusé si le NAM existe déjà : il faut alors un code.
3. L'API lui attribue alors le rôle « patient » dans Keycloak.

## Variables d'environnement

Voir [.env.example](.env.example). Les principales :

| Variable | Rôle |
|---|---|
| `DJANGO_SECRET_KEY` | Clé de signature Django |
| `CHIFFREMENT_CLES`, `CHIFFREMENT_CLE_ACTIVE` | Clés AES-256 du chiffrement applicatif (`v1:<base64>,v2:<base64>` pour la rotation) |
| `EMPREINTE_CLE` | Clé HMAC de l'index aveugle du NAM (distincte de la précédente) |
| `KEYCLOAK_ADMIN_CLIENT_SECRET` | Secret du compte de service de l'API (gestion des comptes), injecté aussi dans Keycloak à l'import |
| `DATABASE_URL`, `REDIS_URL` | Connexions (fixées par docker-compose) |
| `OIDC_ISSUER`, `OIDC_AUDIENCE`, `OIDC_JWKS_URL` | Validation des jetons Keycloak |
| `CHARGER_DONNEES_DEMO` | `true` : charge les données fictives au démarrage |

Aucun secret n'est versionné : `.env` est ignoré par Git ; en production, les secrets viennent de Vault.

## Tests

```powershell
# API (contre le PostgreSQL de docker-compose) : 154 tests + 296 sous-tests de la matrice
. ./scripts/env-local.ps1
cd backend; .\.venv\Scripts\python -m pytest --cov

# Front-end : lint (dont accessibilité), types, tests unitaires
cd frontend; npm run lint; npm run typecheck; npm test

# Bout en bout dans un vrai navigateur (plateforme démarrée)
cd e2e; npm ci; npx playwright install chromium; npx playwright test

# Vérification rapide de l'API avec de vrais jetons Keycloak
./scripts/verifier-api.sh
```

Pour créer l'environnement Python local : `cd backend; py -m venv .venv; .\.venv\Scripts\pip install -r requirements-dev.txt`.

## Structure du dépôt

```
backend/            API Django (une app par domaine : admissions, dme, stocks, portail…)
frontend/           Application React (PWA)
e2e/                Tests de bout en bout Playwright (un parcours par rôle)
infra/docker/       Dockerfiles et configuration NGINX
infra/keycloak/     Domaine Keycloak (rôles, clients, 2FA, comptes de démo)
infra/helm/         Chart Helm (préproduction et production)
infra/argocd/       Applications Argo CD (GitOps)
scripts/            Génération du .env, environnement local, vérification de l'API
docs/               Conception, risques et conformité, exploitation, guide d'étude
.github/            Pipeline CI/CD, Dependabot, gabarits d'issue et de PR
```

## Documentation

- [Document de conception](docs/conception/conception.md) : cas d'utilisation, architecture, matrice des rôles, justification de la pile
- [Modèle de données](docs/conception/modele-donnees.md) : diagramme entité-relation et décisions D1 à D16
- [Analyse de risques et de conformité](docs/risques/analyse-risques.md) : registre des risques, EFVP, Loi 25, LPRPDE, ISO/IEC 27001
- [Dossier d'exploitation](docs/exploitation/exploitation.md) : environnements, sauvegardes, plan de continuité, hébergement
- [Guide d'étude](docs/guide-etude.md) : parcours pour comprendre le projet en profondeur
"# Systeme_numerique_hospitaliere" 
