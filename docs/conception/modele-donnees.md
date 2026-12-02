# Modèle de données

Le code de référence est dans `backend/apps/*/models.py` : chaque décision y est commentée.

## 1. Applications Django et dépendances

| App | Rôle | Dépend de |
|---|---|---|
| `etablissement` | Services, lits | — |
| `comptes` | Utilisateurs, 8 rôles, authentification Keycloak, données de démo | etablissement |
| `patients` | Identité (NAM chiffré + index aveugle) | comptes |
| `referentiel` | Principes actifs, médicaments | — |
| `admissions` | Séjours, affectations de lit, assignations de soins | patients, etablissement |
| `dme` | Antécédents, allergies, diagnostics, notes, signes vitaux, soins, prescriptions, administrations, résultats | patients, admissions, referentiel |
| `stocks` | Articles, lots, mouvements, alertes | referentiel, dme |
| `rendezvous` | Plages de disponibilité, rendez-vous, téléconsultation | patients |
| `portail` | Consentements, demandes Loi 25 | patients |
| `conformite` | Registre des incidents, politique de conservation | — |
| `audit` | Journal d'audit, historique, bris de verre, déclencheurs d'immuabilité | patients |
| `tableau` | Indicateurs agrégés (aucun modèle) | toutes |

Les dépendances vont dans un seul sens. `referentiel` existe pour casser le cycle qui se formerait entre `dme` et `stocks`.

## 2. Diagramme entité-relation

```mermaid
erDiagram
    Service ||--o{ Lit : contient
    Service ||--o{ Utilisateur : "rattache"
    Utilisateur |o--o| Patient : "compte portail"

    Patient ||--o{ Admission : séjours
    Admission ||--o{ AffectationLit : "lits successifs"
    Lit ||--o{ AffectationLit : reçoit
    Admission ||--o{ AssignationSoins : "équipe"
    Utilisateur ||--o{ AssignationSoins : clinicien

    Patient ||--o{ Allergie : ""
    Patient ||--o{ Diagnostic : ""
    Patient ||--o{ NoteClinique : ""
    NoteClinique |o--o{ NoteClinique : "addenda de"
    Patient ||--o{ SigneVital : ""
    Patient ||--o{ ResultatExamen : ""
    Patient ||--o{ Prescription : ""
    Prescription ||--o{ AdministrationMedicament : doses

    PrincipeActif }o--o{ Medicament : compose
    PrincipeActif |o--o{ Allergie : "conflits"
    Medicament ||--o{ Prescription : prescrit
    Medicament |o--o| Article : "en stock"
    Article ||--o{ Lot : ""
    Lot ||--o{ MouvementStock : ""
    AdministrationMedicament |o--o{ MouvementStock : "sortie"
    Article ||--o{ AlerteStock : ""

    Utilisateur ||--o{ PlageDisponibilite : médecin
    Patient ||--o{ RendezVous : ""
    Utilisateur ||--o{ RendezVous : médecin

    Patient ||--o{ ConsentementEvenement : "décisions"
    Patient ||--o{ DemandeDroit : "Loi 25"

    Utilisateur ||--o{ EvenementAudit : auteur
    Utilisateur ||--o{ AccesUrgence : "bris de verre"
    Patient ||--o{ AccesUrgence : ""
```

## 3. Décisions de conception

### D1 · Les règles critiques vivent dans la base de données
Les contraintes `UNIQUE`, `CHECK` et `EXCLUDE` sont appliquées par PostgreSQL. Un bug, un script ou deux requêtes simultanées ne peuvent pas les violer. Le gestionnaire d'erreurs traduit une contrainte violée en 409 (conflit) ou en 400 (valeur hors limites), sans jamais exposer le message SQL.

### D2 · Admission ≠ affectation de lit
Un séjour (`Admission`) passe par plusieurs lits. Chaque passage est une `AffectationLit` (`debut`, `fin`). Un transfert ferme l'affectation courante et en ouvre une autre, dans la même transaction.

### D3 · L'occupation d'un lit est déduite, pas stockée
Il n'y a pas de booléen `Lit.occupe`. Un lit est occupé s'il existe une affectation sans `fin`. La contrainte `un_patient_actif_par_lit` (unique partielle) et le verrou `select_for_update()` garantissent le critère 3.2. C'est vérifié par un vrai test à deux fils d'exécution.

### D4 · … mais le stock garde un solde
`Lot.quantite` est stocké **en plus** du journal `MouvementStock`, pour des raisons de performance. Les deux changent toujours ensemble, sous verrou, et `CHECK (quantite >= 0)` sert de filet de sécurité.

### D5 · Note signée immuable, correction par addenda
`BROUILLON → SIGNEE`, sans retour possible. Trois niveaux de défense : `save()` et `delete()` en Python, contraintes CHECK de cohérence, et déclencheur PostgreSQL qui refuse `UPDATE` et `DELETE` même en SQL direct.

### D6 · Index aveugle pour le NAM
`nam` est chiffré en AES-256-GCM (réversible). `nam_empreinte` est un HMAC-SHA256 avec une autre clé (déterministe, irréversible). On peut ainsi chercher un patient par NAM et garantir l'unicité sans stocker le NAM en clair. Un simple SHA-256 ne suffirait pas : il n'existe que quelques millions de NAM possibles, et on pourrait tous les hacher.

### D7 · Doublons : avertir plutôt que bloquer
L'index sur `(nom, prenom, date_naissance)` n'est **pas** unique, car deux personnes peuvent partager ces valeurs. L'API renvoie un 409 « doublon possible » avec les candidats, et l'agent confirme.

### D8 · Rien n'est supprimé
`on_delete=PROTECT` partout. Une allergie erronée devient `refutee`, un diagnostic `errone`, un mouvement de stock se corrige par un ajustement, un compte se désactive.

### D9 · Journal d'audit en ajout seulement, sans clé étrangère vers le dossier
`EvenementAudit` et `Historique` refusent la modification et la suppression en Python (y compris `QuerySet.update/delete`) **et** en SQL (déclencheur). Ils stockent `patient_id` comme simple identifiant, donc le journal reste intact quoi qu'il arrive aux autres tables. En production, il est en plus exporté vers un stockage WORM.

### D10 · Lien de soins
La matrice dit *quoi*, le lien de soins dit *sur qui*. Un patient est accessible s'il est hospitalisé dans le service du clinicien, s'il lui est assigné, ou par bris de verre actif.

### D11 · Confidentialité par défaut
Un résultat n'est visible au portail qu'après publication explicite. Un consentement absent vaut « non ».

### D12 · UUID pour les données nominatives
Ils sont impossibles à deviner dans une URL. Ce n'est pas un contrôle d'accès, seulement une couche de plus.

### D13 · L'historique est chiffré
L'historique d'une note contient l'ancien texte clinique. Le stocker en clair annulerait le chiffrement de la note. `Historique.changements_json` est donc un `ChampChiffre`, et un test le vérifie directement en SQL.

### D14 · Rendez-vous : contrainte d'EXCLUSION
Une contrainte unique ne détecte pas que 14 h 00-14 h 30 et 14 h 15-14 h 45 se chevauchent. `EXCLUDE USING gist (tstzrange(debut, fin) WITH &&, medecin WITH =) WHERE statut <> 'annule'` le garantit, avec l'extension `btree_gist`.

### D15 · Consentement = journal d'événements
Chaque décision (accorder, retirer) est une nouvelle ligne, jamais modifiée. L'état actuel est la décision la plus récente. On garde ainsi la preuve datée exigée par la Loi 25.

### D16 · Chiffrement versionné
Le format stocké est `v1:<nonce>:<chiffré>`. Pour faire tourner les clés, on ajoute `v2`, on la rend active, et les valeurs `v1` restent lisibles jusqu'à leur re-chiffrement.

## 4. Limites connues

- On ne peut pas filtrer ni trier sur un champ chiffré (NAM, contenu des notes). C'est le prix du chiffrement applicatif.
- Les durées de conservation sont configurables (`PolitiqueConservation`), mais leur application automatique (anonymisation, destruction) reste une procédure documentée, pas une tâche planifiée.
- Le modèle est pensé pour une correspondance HL7 FHIR (Patient, Encounter, Condition, AllergyIntolerance, MedicationRequest, Observation, Appointment, Consent), mais l'interface FHIR n'est pas implémentée (hors portée).
