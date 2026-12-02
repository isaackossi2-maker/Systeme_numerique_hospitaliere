# Guide d'étude

Le projet est complet et fonctionne. Ce guide propose un ordre pour le comprendre en profondeur. Chaque étape suit le même schéma : **lire** quelques fichiers, **comprendre** un concept, **expérimenter** (casser quelque chose et observer), puis **répondre** à une question.

Pour expérimenter sans risque, crée une branche Git ; tu pourras tout annuler.

---

## Étape 1 · Lancer et explorer (1 h)

- `docker compose up --build`, puis connecte-toi successivement avec `admission`, `dr.martin`, `dre.lefebvre` et `patient.tremblay`.
- Ouvre http://localhost:8000/api/docs/ : toute l'API, documentée automatiquement.
- Ouvre http://localhost:8025 (Mailpit) : les courriels envoyés par la plateforme.

**Question** : avec `dre.lefebvre`, ouvre le dossier de Marie Tremblay. Pourquoi l'accès est-il refusé, alors qu'elle est médecin ?

## Étape 2 · Le modèle de données (2 h)

- Lis : [modele-donnees.md](conception/modele-donnees.md), puis [admissions/models.py](../backend/apps/admissions/models.py) et [dme/models.py](../backend/apps/dme/models.py).
- **Concepts** : contrainte unique partielle, contrainte CHECK, `on_delete=PROTECT`.
- **Expérience** : dans `docker compose exec db psql -U app saint_charles`, essaie d'insérer une 2e affectation active sur un lit occupé. Lis le message d'erreur.

**Question** : pourquoi n'y a-t-il pas de champ `occupe` sur `Lit`, alors que `Lot` a bien un champ `quantite` ? (indice : D3 et D4)

## Étape 3 · La concurrence (1 h 30)

- Lis : [admissions/services.py](../backend/apps/admissions/services.py) (`affecter_lit`) et le test `test_deux_requetes_simultanees_ne_donnent_jamais_le_meme_lit` dans [admissions/test_api.py](../backend/apps/admissions/test_api.py).
- **Concepts** : condition de course, `select_for_update()`, transaction, `threading.Barrier`.
- **Expérience** : retire `.select_for_update()` et relance ce test plusieurs fois. Qu'est-ce qui protège encore ? Retire aussi la contrainte (nouvelle migration) : le test finit par échouer. Remets tout en place.

**Question** : pour les rendez-vous, pourquoi une contrainte d'EXCLUSION plutôt qu'une contrainte UNIQUE ? (D14)

## Étape 4 · Authentification OIDC (2 h)

- Lis : [comptes/authentification.py](../backend/apps/comptes/authentification.py), [frontend/src/auth/keycloak.ts](../frontend/src/auth/keycloak.ts), [infra/keycloak/saint-charles-realm.json](../infra/keycloak/saint-charles-realm.json).
- **Concepts** : JWT (en-tête, charge utile, signature), RS256 et JWKS, PKCE, `iss`, `aud`, `exp`, flux conditionnel de 2FA.
- **Expérience** : obtiens un jeton (voir `scripts/verifier-api.sh`) et colle-le dans un décodeur JWT **hors ligne**. Repère `realm_access.roles`, `aud` et `exp`.
- Lis les tests de [comptes/tests.py](../backend/apps/comptes/tests.py) : jeton expiré, mauvaise audience, autre clé, algorithme `none`.

**Question** : pourquoi l'API n'accepte-t-elle **que** RS256 ? Que se passerait-il si elle acceptait aussi HS256 ? (cherche « JWT algorithm confusion »)

## Étape 5 · Le contrôle d'accès (3 h, le cœur du projet)

- Lis dans l'ordre : [commun/permissions.py](../backend/apps/commun/permissions.py) (la matrice), [commun/lien_soins.py](../backend/apps/commun/lien_soins.py), [commun/vues.py](../backend/apps/commun/vues.py), [commun/test_matrice.py](../backend/apps/commun/test_matrice.py).
- **Concepts** : refus par défaut, RBAC, contrôle contextuel (lien de soins), IDOR, défense en profondeur.
- **Expérience 1** : dans `MATRICE`, donne `notes.lire` au rôle `direction`. Lance `pytest apps/commun/test_matrice.py` : le test te dit exactement ce qui a changé.
- **Expérience 2** : ajoute une permission sans cas de test. Quel test échoue, et pourquoi ce garde-fou est-il précieux ?
- **Expérience 3** : regarde comment le portail patient trouve « le patient connecté » ([portail/views.py](../backend/apps/portail/views.py)). Pourquoi aucune route du portail n'accepte-t-elle un `patient_id` ?

**Question** : quelle est la différence entre la matrice (rôle) et le lien de soins ? Donne un exemple où l'un dit oui et l'autre non.

## Étape 6 · Chiffrement et traçabilité (2 h)

- Lis : [commun/chiffrement.py](../backend/apps/commun/chiffrement.py), [commun/journal.py](../backend/apps/commun/journal.py), [audit/models.py](../backend/apps/audit/models.py), la migration [0003_immuabilite_postgresql.py](../backend/apps/audit/migrations/0003_immuabilite_postgresql.py).
- **Concepts** : AES-GCM (nonce, tag), HMAC et index aveugle, rotation des clés, déclencheur PostgreSQL.
- **Expérience** : `SELECT nam, nam_empreinte FROM patients_patient LIMIT 3;`. Puis essaie `UPDATE audit_evenementaudit SET action='x';` et `DELETE FROM dme_noteclinique WHERE statut='signee';`.

**Question** : l'historique d'une note est chiffré (D13). Qu'aurait-on perdu s'il ne l'était pas ?

## Étape 7 · Les fonctions métier (2 h)

- Prescription et allergie : [dme/services.py](../backend/apps/dme/services.py), puis essaie dans l'interface (`dr.martin`, prescrire de la pénicilline à Marie Tremblay).
- Administration et stock : `administrer` puis [stocks/services.py](../backend/apps/stocks/services.py) (PEPS, `transaction.on_commit`).
- Loi 25 : [portail/models.py](../backend/apps/portail/models.py) (consentement en journal d'événements, échéance de 30 jours).

**Question** : pourquoi la notification d'alerte de stock part-elle dans `transaction.on_commit` plutôt qu'immédiatement ?

## Étape 8 · Le front-end (2 h)

- Lis : [App.tsx](../frontend/src/App.tsx), [api/client.ts](../frontend/src/api/client.ts), [pages/dossier/Prescriptions.tsx](../frontend/src/pages/dossier/Prescriptions.tsx), [i18n/i18n.test.ts](../frontend/src/i18n/i18n.test.ts).
- **Concepts** : TanStack Query (cache, invalidation), gestion des 403 et 409, accessibilité (lien d'évitement, focus visible, libellés), PWA sans cache des données de santé.

**Question** : le menu cache les pages qu'un rôle ne peut pas voir. Est-ce une mesure de sécurité ? Pourquoi ?

## Étape 9 · Conteneurs et production (3 h)

- Lis : [api.Dockerfile](../infra/docker/api.Dockerfile), [web.Dockerfile](../infra/docker/web.Dockerfile), [nginx.conf.template](../infra/docker/nginx.conf.template), [docker-compose.yml](../docker-compose.yml), puis le chart [infra/helm/saint-charles](../infra/helm/saint-charles).
- **Concepts** : construction multi-étapes, utilisateur non root, système de fichiers en lecture seule, sondes, HPA, PDB, NetworkPolicy, GitOps, « même image partout ».
- **Expérience** : `docker run --rm -v ${PWD}/infra/helm:/c -w /c alpine/helm:3.16.4 template sc saint-charles` et lis le YAML produit.
- Lis [entetes-securite.inc.template](../infra/docker/entetes-securite.inc.template) : pourquoi les en-têtes sont-ils inclus dans **chaque** `location` ?

## Étape 10 · CI/CD et exploitation (2 h)

- Lis : [.github/workflows](../.github/workflows), [exploitation.md](exploitation/exploitation.md), [analyse-risques.md](risques/analyse-risques.md).

**Question** : en production, où se trouve la clé de chiffrement du NAM, et qui peut la lire ?

---

## Pièges rencontrés pendant la construction (tous corrigés)

Ces problèmes sont survenus pour de vrai en construisant le projet. Ce sont d'excellents sujets d'étude :

| Problème | Cause | Leçon |
|---|---|---|
| Tests très lents | Hachage PBKDF2 des mots de passe de test | Un algorithme de mot de passe est lent **exprès** |
| Connexions qui expirent sous Windows | `localhost` résolu en IPv6 (`::1`), Docker n'écoutant qu'en IPv4 | Utiliser `127.0.0.1` ou écouter sur les deux |
| En-tête CSP absent | `add_header` dans une `location` NGINX annule ceux du `server` | Toujours vérifier les en-têtes **réellement** renvoyés |
| 409 au login après réimport de Keycloak | Nouvel identifiant `sub`, même nom d'utilisateur | Relier par nom = prise de contrôle de compte en production |
| Transaction cassée après une contrainte violée | `IntegrityError` hors savepoint | `transaction.atomic()` autour des écritures dans une vue |
| NGINX ne démarre pas en lecture seule | `tmpfs` appartenant à root, NGINX non root | Les permissions comptent même en mémoire |
