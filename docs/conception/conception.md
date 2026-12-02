# Document de conception

## 1. Cas d'utilisation

| # | Acteur | Cas d'utilisation | Règles clés |
|---|---|---|---|
| CU-01 | Agent d'admission | Inscrire un patient | Doublon : même NAM → refus ; même nom + date de naissance → avertissement à confirmer |
| CU-02 | Agent d'admission | Admettre, attribuer un lit | Un lit n'est jamais attribué deux fois (verrou + contrainte unique partielle) |
| CU-03 | Agent d'admission | Transférer, donner congé | Le transfert ferme l'affectation courante et en ouvre une autre, en une transaction |
| CU-04 | Médecin | Rédiger, signer, corriger une note | Note signée immuable ; correction par addenda ; historique complet |
| CU-05 | Médecin | Prescrire | Alerte si conflit avec une allergie (principe actif ou classe) ; dérogation justifiée et tracée |
| CU-06 | Médecin | Publier un résultat au patient | Non visible par défaut (confidentialité par défaut) |
| CU-07 | Infirmier(ère) | Consigner signes vitaux et soins | Bornes de plausibilité en base |
| CU-08 | Infirmier(ère) | Administrer un médicament | Sortie de stock automatique (PEPS), alerte si seuil franchi, tout ou rien |
| CU-09 | Clinicien | Accès d'urgence (bris de verre) | Justification ≥ 20 caractères, expiration (60 min), tracé séparément, révisé |
| CU-10 | Gestionnaire des stocks | Réceptions, sorties, ajustements | Solde jamais négatif ; journal non modifiable |
| CU-11 | Patient | Prendre, déplacer, annuler un rendez-vous | Créneau unique (contrainte d'exclusion PostgreSQL) |
| CU-12 | Patient / médecin | Téléconsultation | Lien unique (256 bits), valide de −15 min à +30 min, réservé au patient et à son médecin |
| CU-13 | Patient | Gérer ses consentements | Par finalité, non accordés par défaut, historique daté |
| CU-14 | Patient | Demande d'accès, de rectification, de portabilité | Échéance 30 jours ; export JSON immédiat |
| CU-15 | Patient | Voir qui a consulté son dossier | Liste issue du journal d'audit, bris de verre signalés |
| CU-16 | RPRP | Réviser les bris de verre, traiter les demandes, tenir le registre des incidents | Refus motivé ; incident grave non clos sans avis à la CAI et aux personnes |
| CU-17 | Direction | Consulter les indicateurs, exporter en CSV | Agrégats seulement, calculés en SQL |
| CU-18 | Administrateur système (TI) | Inviter le personnel, gérer rôles et service, désactiver, réinitialiser la 2FA, consulter le journal | Invitation par courriel (jamais de mot de passe connu de l'admin) ; pas de modification de son propre compte ; jamais moins d'un administrateur actif ; aucun accès clinique |
| CU-19 | Personne du public | S'inscrire au portail | Compte Keycloak sans rôle ; liaison par code d'activation (dossier existant) ou création de dossier (NAM inconnu seulement) ; rôle « patient » attribué ensuite |
| CU-20 | Agent d'admission | Remettre un code d'activation du portail | Après vérification de l'identité ; code à usage unique, 7 jours, stocké en empreinte, affiché une seule fois |

## 2. Architecture

```mermaid
flowchart TB
    nav[Navigateur / PWA] -->|HTTPS| ingress[Ingress NGINX + cert-manager<br/>TLS 1.2+, HSTS, limitation du débit]
    nav -->|OIDC + PKCE| kc[Keycloak<br/>2FA, verrouillage, sessions 15 min]
    ingress --> web[Front-end React<br/>NGINX non root, CSP]
    web -->|/api| api[API Django<br/>3 à 12 réplicas, sans état]
    api -->|JWKS : clés publiques| kc
    api --> pg[(PostgreSQL 16<br/>CloudNativePG, primaire + répliques)]
    api --> redis[(Redis 7<br/>cache, files)]
    worker[Workers Celery<br/>rappels, alertes, échéances] --> pg
    worker --> redis
    worker -->|SMTP au Canada| mail[Relais courriel]
    vault[Vault] -.->|External Secrets| api
    pg -.->|WAL continu + sauvegardes chiffrées| s3[(Stockage objet<br/>2e région canadienne)]
```

**Principes**

- **Monolithe modulaire** : une seule API, une app Django par domaine. Plus simple à exploiter que des microservices, avec des frontières nettes (les dépendances entre apps vont dans un seul sens).
- **API sans état** : aucune session en mémoire. Le jeton JWT est vérifié à chaque requête avec la clé publique de Keycloak, ce qui permet d'ajouter des réplicas.
- **Défense en profondeur** : chaque règle critique existe à plusieurs niveaux (interface → API → base de données). Par exemple, une note signée est protégée par le code Python, par une contrainte CHECK et par un déclencheur PostgreSQL.
- **Segmentation réseau** : des NetworkPolicies refusent tout par défaut. Seuls l'API et les workers parlent à PostgreSQL.

### Parcours d'une requête au DME

1. Le navigateur envoie `GET /api/patients/<id>/notes/` avec `Authorization: Bearer <jwt>`.
2. `AuthentificationKeycloak` vérifie la signature RS256, l'émetteur, l'audience et l'expiration, puis synchronise les rôles.
3. `PermissionMatrice` consulte la matrice : ce rôle a-t-il `notes.lire` ? Sinon : 403, journalisé.
4. `VueDossierPatient.initial` vérifie le **lien de soins** (service, assignation ou bris de verre actif). Sinon : 403, journalisé.
5. La réponse est envoyée et la consultation est inscrite au journal d'audit, avec sa raison (`service`, `assignation` ou `bris_de_verre`).

## 3. Matrice des rôles et permissions

Source de vérité : [backend/apps/commun/permissions.py](../../backend/apps/commun/permissions.py). Elle est vérifiée par [test_matrice.py](../../backend/apps/commun/test_matrice.py) : pour **chaque** permission et **chaque** rôle, un rôle autorisé reçoit 2xx, et un rôle non autorisé reçoit 403 avec journalisation.

| Permission | Admin TI | Admission | Médecin | Infirm. | Stocks | Direction | RPRP | Patient |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Gérer comptes et rôles | ✓ | | | | | | | |
| Consulter le journal d'audit | ✓ | | | | | | ✓ | le sien¹ |
| Identité du patient : lecture | | ✓ | ✓ | ✓ | | | | le sien¹ |
| Identité du patient : écriture | | ✓ | ✓ | | | | | |
| Code d'activation du portail | | ✓ | | | | | | |
| Admission, transfert | | ✓ | | | | | | |
| Congé | | ✓ | ✓² | | | | | |
| Notes, diagnostics, antécédents | | | ✓ | lecture | | | | |
| Allergies | | | ✓ | ✓ | | | | |
| Soins et signes vitaux | | | lecture | ✓ | | | | |
| Prescrire | | | ✓ | lecture | | | | |
| Administrer un médicament | | | | ✓ | | | | |
| Résultats (et publication) | | | ✓ | lecture | | | | publiés¹ |
| Rendez-vous | | ✓ | ✓ | | | | | les siens¹ |
| Inventaire et mouvements | | | | lecture | ✓ | | | |
| Consentements | | saisie | lecture | lecture | | | | ✓¹ |
| Tableau de bord | | | | | stocks | ✓ | | |
| Bris de verre : déclencher | | | ✓ | ✓ | | | | |
| Bris de verre : réviser | | | | | | | ✓ | |
| Demandes Loi 25, incidents, conservation | | | | | | | ✓ | |

¹ Par les routes `/api/portail/…`, qui ne renvoient **que** les données du patient identifié par son jeton (aucun identifiant dans l'URL).
² Uniquement pour ses patients (lien de soins).

**Compléments à la matrice de l'énoncé**

- **Rôle RPRP** : la Loi 25 exige un responsable de la protection des renseignements personnels. Ce rôle traite les demandes, tient le registre des incidents et révise les bris de verre, sans accès au DME (moindre privilège, comme la Direction).
- **Allergies** modifiables par l'infirmière : elle les documente souvent à l'accueil. C'est une information de sécurité, plus elle est saisie tôt, mieux c'est.
- **Lien de soins** : pour les rôles cliniques, la matrice dit *quoi* et le lien de soins dit *sur qui*.
- **Compte sans rôle** (inscription en cours) : accès à `/api/moi/` et aux deux routes `/api/inscription/…` seulement. Tout le reste est refusé par la matrice.

## 3 bis. Gestion des identités

```mermaid
sequenceDiagram
    participant A as Admin système
    participant API as API Django
    participant KC as Keycloak
    participant P as Personne invitée
    A->>API: POST /api/comptes/ (nom, courriel, rôles, service)
    API->>KC: créer l'utilisateur, attribuer les rôles (compte de service)
    API->>KC: execute-actions-email (mot de passe, 2FA, courriel)
    KC-->>P: courriel d'invitation (lien 72 h)
    P->>KC: choisit son mot de passe, configure la 2FA
    Note over API,KC: Si une étape échoue : le compte Keycloak est supprimé (action compensatoire)
```

Le **compte de service** `saint-charles-admin-api` n'a que les droits `manage-users`, `view-users`, `query-users` et `view-realm`. Il ne peut pas modifier la configuration du domaine, et l'API refuse d'attribuer un rôle hors de la liste des 8 rôles métier.

## 4. Justification de la pile technologique

L'énoncé propose NestJS + Prisma et accepte Django + DRF. **Django a été retenu** :

| Critère | Django + DRF |
|---|---|
| Sécurité par défaut | Protection CSRF, échappement automatique, ORM paramétré (injections SQL), validateurs de mots de passe, en-têtes de sécurité intégrés |
| Contraintes en base | `UniqueConstraint(condition=…)`, `CheckConstraint`, `ExclusionConstraint` (PostgreSQL) se déclarent dans le modèle et se migrent |
| Migrations | Générées et versionnées, vérifiées en CI (`makemigrations --check`) |
| Maturité | Version LTS 5.2 (support jusqu'en 2028), écosystème santé et administration publique |
| Documentation API | OpenAPI 3 générée (drf-spectacular), Swagger sur `/api/docs/` |

La limite assumée : deux langages (Python, TypeScript) au lieu d'un. Les types partagés de l'énoncé (`packages/shared`) sont remplacés par le schéma OpenAPI, dont on peut générer des types TypeScript.

Le reste de la pile suit l'énoncé. **Celery** remplace BullMQ (équivalent Python, Redis comme file).

| Besoin | Choix | Pourquoi |
|---|---|---|
| Identité | Keycloak | 2FA, WebAuthn, verrouillage, sessions ; auto-hébergé au Canada |
| Base | PostgreSQL 16 | Transactions, contraintes d'exclusion, déclencheurs, réplication |
| Chiffrement des champs | `cryptography` (AES-256-GCM) + HMAC | Chiffrement authentifié ; index aveugle pour chercher sans déchiffrer |
| Front-end | React + MUI | Composants accessibles, PWA sans 2e base de code |
| Orchestration | Kubernetes + Helm + Argo CD | Haute disponibilité, GitOps, retour arrière |
