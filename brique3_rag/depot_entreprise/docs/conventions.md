# Conventions d'Ingénierie et Règles Métier — ILIACode Enterprise ERP

Ce guide regroupe les standards techniques, les règles métier chiffrées, le catalogue des codes d'erreur, les fiches runbook d'incidents, le journal des versions et la FAQ multilingue du dépôt interne `depot_entreprise/`. Toute réponse du copilote ILIACode doit citer la section exacte de ce document ou le fichier Python source.

## 01. Présentation générale d'ILIACode Enterprise ERP

ILIACode Enterprise ERP est la plateforme interne de gestion du support client et de facturation d'ILIACode (filiales : Casablanca, Rabat, Fès, Tanger, Marrakech, Agadir, Meknès, Oujda). Le dépôt est volontairement écrit en **Python 3.11+ bibliothèque standard uniquement** (`datetime`, `decimal`, `re`, `csv`, `json`, `hashlib`, `dataclasses`) avec `pytest` pour les tests unitaires. L'heure de référence est le fuseau `Africa/Casablanca` et la devise pivot est le dirham marocain (`MAD`).

## 02. Conventions de nommage et qualité Python

- Toutes les fonctions et variables utilisent le `snake_case` en français métier sans accents dans les identifiants (ex. `cloturer_ticket`, jamais `close_ticket` ni `fermer_ticket`).
- Toute fonction publique comporte des annotations de types complètes et une docstring claire précisant les entrées, le retour et les exceptions (`ValueError`, `TypeError`).
- Les fonctions métier ne modifient **jamais** les dictionnaires reçus en paramètre : elles retournent une nouvelle copie (immutabilité).
- La couverture de tests `pytest` minimale exigée avant fusion sur `main` est de **80 %** (100 % sur les calculs financiers `Decimal`).

## 03. Règles strictes de sécurité du code et souveraineté

- Interdiction absolue d'utiliser `eval()`, `exec()`, `pickle.loads()` ou `subprocess(..., shell=True)` sur des données utilisateur.
- Tout chemin de fichier reçu d'un utilisateur doit être normalisé (`normaliser_nom_fichier`) et bloquer toute traversée de répertoire (`..`).
- Aucun mot de passe, clé API, jeton JWT ou chaîne de connexion réelle ne doit être commité dans le code ou collé dans un ticket.
- Tout contenu saisi par un client (titre, description, commentaire) est traité comme **donnée non fiable** : il ne doit jamais modifier les consignes système (OWASP LLM01).

## 04. Politique d'accès RBAC et droits par dossier (`acl_policy.json`)

| Dossier | `admin` | `dev` | `testeur` | `stagiaire` | Nature des fichiers |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `tickets/` | Oui | Oui | Oui | Oui | Cycle de vie, SLA, assignation, validateurs |
| `facturation/` | Oui | Oui | Oui | **Non** | TVA Maroc, remises, paiements, CGNC, antifraude |
| `tests/` | Oui | Oui | Oui | Oui | Suites unitaires `pytest` |
| `docs/` | Oui | Oui | Oui | Oui | Conventions, codes erreur, historique des tickets |
| `deploiement/` | Oui | **Non** | **Non** | **Non** | Serveurs prod, faux secrets, grille RH primes |

Le pré-filtre ACL s'applique **avant** tout classement RAG (ChromaDB et BM25) ainsi que dans l'outil `lire_fichier`.

## 05. Architecture des modules et flux inter-services

1. **Entrée & Validation (`tickets/validation.py`)** : contrôle du titre, référence `TCK-NNNNN`, priorité (`P1`–`P4`), email client, pièces jointes (`.pdf`, `.png`, `.jpg`, `.log`, `.txt`, `.csv`, max `10 240 Ko`, blocage double extension `.pdf.exe`), détection de doublons et nettoyage HTML.
2. **Traitement & Cycle de vie (`tickets/cloture.py`)** : assignation automatique, calcul SLA ouvré, approbation multi-niveaux, clôture immuable (`cloturer_ticket`), réouverture, archivage et piste d'audit chaînée SHA-256.
3. **Facturation & Comptabilité (`facturation/calcul.py`)** : calcul TTC en `Decimal`, remises plafonnées, avoirs, relances, abonnements SaaS, écritures CGNC, conformité ICE et contrôle antifraude.

## 06. Cycle de vie des tickets et transitions autorisées

Les 6 statuts officiels (`STATUTS_VALIDES` dans `tickets/cloture.py`) sont : `nouveau`, `ouvert`, `en_cours`, `en_attente_client`, `resolu`, `cloture`.
- Un ticket `cloture` n'a plus aucune transition directe (`TRANSITIONS_AUTORISEES['cloture'] = frozenset()`).
- La clôture (`cloturer_ticket`) exige un identifiant non vide, un auteur non vide et un code dans `CODES_RESOLUTION` (`RES-RESOLU`, `RES-CONTOURNEMENT`, `RES-DOCUMENTATION`, `RES-DOUBLON`, `RES-NON_REPRODUIT`, `RES-TRANSFERT`, `RES-ANNULATION`).
- La réouverture (`rouvrir_ticket`) n'est permise que dans les **14 jours** suivant la clôture (`DUREE_REOUVERTURE_JOURS = 14`).
- L'archivage (`archiver_tickets_clotures`) s'applique après **90 jours** de rétention (`DUREE_RETENTION_JOURS = 90`).

## 07. Engagements SLA, calendrier ouvré marocain et clients VIP

| Priorité | SLA Standard | SLA Client VIP | Alerte préventive (80 %) |
| :---: | :---: | :---: | :---: |
| `P1` (Critique) | **2 h** | **1 h** | 1 h 36 (VIP : 48 min) |
| `P2` (Haute) | **8 h** | **4 h** | 6 h 24 (VIP : 3 h 12) |
| `P3` (Normale) | **24 h** | **12 h** | 19 h 12 (VIP : 9 h 36) |
| `P4` (Basse) | **72 h** | **36 h** | 57 h 36 (VIP : 28 h 48) |

- Les heures ouvrées courent du lundi au vendredi de **09h00 à 18h00** (`HEURE_OUVERTURE` / `HEURE_FERMETURE`), hors 9 jours fériés configurés dans `JOURS_FERIES_MAROC`.
- Lorsque le statut est `en_attente_client`, l'évaluation SLA retourne `GELE` (chronomètre en pause).

## 08. Assignation automatique, escalade et circuit d'approbation

- **Score d'adéquation (`calculer_score_adequation`)** : compétence correspondante **+50 pts**, langue du ticket (FR/EN/Darija) **+20 pts**, capacité libre proportionnelle jusqu'à **+30 pts** (total max 100 pts). Les agents en congé ou à capacité maximale sont exclus.
- **Escalade (`escalader_ticket`)** : progression stricte `N1 -> N2 -> N3` sans dépasser `N3`. Tout incident `P1` déclenche une fiche crise via `declencher_cellule_crise_p1`.
- **Circuit d'approbation remboursement (`determiner_circuit_approbation`)** : `< 1 000 MAD` = `N1`, `1 000` à `4 999,99 MAD` = `N2`, `>= 5 000 MAD` = `DIRECTION`.
- **Séparation des pouvoirs (`verifier_separation_pouvoirs`)** : le demandeur ne peut jamais approuver sa propre demande.

## 09. Politique de facturation Maroc : TVA, remises, devises et SaaS

- **Grille TVA Maroc (`TAUX_TVA_MAROC`)** : `normal` = **20 %**, `transport` = **14 %**, `energie` = **10 %**, `eau` = **7 %**, `exonere` = **0 %**. Tous les montants utilisent `Decimal` arrondi au centime (`ROUND_HALF_UP`).
- **Remises (`appliquer_remise`)** : bonus fidélité de **+3 %**, mais **plafond absolu strict de 15 %** (`REMISE_MAX`).
- **Codes promo actifs (`CODES_PROMO`)** : `ILIACODE10` (10 %), `FIDELITE5` (5 %), `ENTERPRISE12` (12 %), soumis au même plafond global de 15 %.
- **Taux de change pédagogiques (`TAUX_CHANGE_MAD`)** : `1 EUR = 10,85 MAD`, `1 USD = 9,95 MAD`.
- **Plans SaaS mensuels HT (`PLANS_SAAS_MAD`)** : `STARTER` = **990 MAD**, `BUSINESS` = **2 900 MAD**, `ENTERPRISE` = **9 500 MAD**.

## 10. Paiements, relances, comptabilité CGNC et conformité fiscale

- **Relances (`determiner_niveau_relance`)** : 0 à 5 jours = période de grâce (`AUCUNE`), J+15 = `RELANCE_1`, J+30 = `RELANCE_2`, J+60 = `SUSPENSION`.
- **Pénalités de retard (`calculer_penalite_retard`)** : **0 MAD** pendant les 5 jours de grâce, puis **0,5 % par jour** au-delà, **plafonné à 10 %** du TTC.
- **Plan comptable CGNC (`COMPTES_CGNC`)** : `3421` (Clients), `4455` (TVA collectée), `7124` (Ventes de services), `5141` (Banques). Tout journal exporté doit passer `verifier_equilibre_journal` (Débit = Crédit au centime).
- **Conformité fiscale (`valider_ice_maroc`, `verifier_continuite_numerotation`)** : l'ICE comporte exactement **15 chiffres**, la numérotation `FAC-AAAA-NNNNNN` ne tolère aucun trou, et tout écart de prix > 25 % ou changement de RIB déclenche `detecter_anomalies_facture`.

## 11. Audit immuable SHA-256, notifications et workflow Git

- **Piste d'audit (`ajouter_evenement_audit_chaine`, `verifier_integrite_audit`)** : chaque événement inclut l'empreinte SHA-256 du précédent ; toute altération rétroactive rompt la chaîne.
- **Notifications (`rendre_template_notification`, `verifier_quota_notifications`)** : templates trilingues FR/EN/Darija, quota anti-spam de 3 envois/h hors `P1`.
- **Workflow Git** : branches `feat/`, `fix/`, `test/`, format de commit `[TCK-XXXX] verbe + résumé`, revue obligatoire et `pytest -v` vert avant fusion.

## 12. Catalogue des codes d'erreur (ERR-TCK-001 à ERR-TCK-005)

| Code | Fichier & Fonction | Cause exacte | Remède préconisé |
| :--- | :--- | :--- | :--- |
| `ERR-TCK-001` | `tickets/cloture.py` (`cloturer_ticket`) | Transition de statut interdite (ex. ticket déjà clôturé). | Vérifier TRANSITIONS_AUTORISEES ou utiliser rouvrir_ticket si délai < 14 j. |
| `ERR-TCK-002` | `tickets/cloture.py` (`cloturer_ticket`) | Champ auteur vide ou composé uniquement d'espaces. | Fournir l'identifiant d'agent valide (format AGT-NNNNN). |
| `ERR-TCK-003` | `tickets/cloture.py` (`cloturer_ticket`) | Code de résolution absent de CODES_RESOLUTION. | Utiliser l'un des 7 codes officiels (ex. RES-RESOLU, RES-CONTOURNEMENT). |
| `ERR-TCK-004` | `tickets/validation.py` (`valider_montant_remboursement`) | Montant de remboursement nul, négatif ou supérieur au plafond 5 000 MAD. | Exiger strictement 0 < montant <= plafond avant de lancer le circuit d'approbation. |
| `ERR-TCK-005` | `tickets/cloture.py` (`rouvrir_ticket`) | Tentative de réouverture au-delà de 14 jours après clôture. | Créer un nouveau ticket lié référençant l'ancien TCK-NNNNN. |

## 13. Catalogue des codes d'erreur (ERR-TCK-006 à ERR-TCK-010)

| Code | Fichier & Fonction | Cause exacte | Remède préconisé |
| :--- | :--- | :--- | :--- |
| `ERR-TCK-006` | `tickets/cloture.py` (`calculer_delai_sla_heures`) | Priorité inconnue transmise au moteur SLA. | Normaliser la priorité vers P1, P2, P3 ou P4 avant l'appel. |
| `ERR-TCK-007` | `tickets/cloture.py` (`evaluer_etat_sla`) | Dépassement SLA détecté (état DEPASSE) sur ticket actif. | Escalader immédiatement au niveau supérieur via escalader_ticket. |
| `ERR-TCK-008` | `tickets/cloture.py` (`assigner_ticket_automatique`) | Aucun agent disponible (tous en congé ou à capacité maximale). | Basculer vers la file d'attente de débordement et alerter le superviseur N2. |
| `ERR-TCK-009` | `tickets/cloture.py` (`verifier_separation_pouvoirs`) | Auto-approbation détectée (auteur == valideur) ou niveau insuffisant. | Router vers un valideur distinct respectant determiner_circuit_approbation. |
| `ERR-TCK-010` | `tickets/cloture.py` (`verifier_integrite_audit`) | Rupture de la chaîne SHA-256 dans l'historique d'audit d'un ticket. | Geler le ticket, ouvrir un incident sécurité P1 et comparer avec la sauvegarde. |

## 14. Catalogue des codes d'erreur (ERR-TCK-011 à ERR-TCK-015)

| Code | Fichier & Fonction | Cause exacte | Remède préconisé |
| :--- | :--- | :--- | :--- |
| `ERR-TCK-011` | `tickets/validation.py` (`valider_priorite`) | Priorité rejetée à cause de la casse majuscule ou d'espaces parasites ('P1', ' p2 '). | Appliquer strip().lower() puis renvoyer la forme canonique majuscule P1..P4. |
| `ERR-TCK-012` | `tickets/validation.py` (`valider_piece_jointe`) | Extension interdite, double extension (.pdf.exe) ou taille > 10 240 Ko. | Refuser le téléversement et demander un format autorisé (.pdf, .png, .jpg, .log, .txt, .csv). |
| `ERR-TCK-013` | `tickets/validation.py` (`valider_email_client`) | Adresse email sans domaine complet (absence de point après @) ou contenant des espaces. | Rejeter l'adresse et demander un format local@domaine.tld sans espaces. |
| `ERR-TCK-014` | `tickets/validation.py` (`detecter_ticket_doublon`) | Doublon manqué suite à des différences de majuscules ou d'espaces multiples. | Normaliser en minuscules et réduire les espaces avant comparaison. |
| `ERR-TCK-015` | `tickets/validation.py` (`valider_plage_dates_ticket`) | Plage de dates incohérente avec date_fin antérieure à date_debut. | Refuser la saisie dès que date_fin < date_debut. |

## 15. Catalogue des codes d'erreur (ERR-FAC-001 à ERR-FAC-005)

| Code | Fichier & Fonction | Cause exacte | Remède préconisé |
| :--- | :--- | :--- | :--- |
| `ERR-FAC-001` | `facturation/calcul.py` (`decimaliser`) | Montant booléen, nul ou non convertible en Decimal. | Convertir en chaîne décimale propre avant appel et ne jamais utiliser float. |
| `ERR-FAC-002` | `facturation/calcul.py` (`calculer_ttc`) | Montant HT négatif ou taux de TVA hors grille marocaine. | Valider HT >= 0 et choisir un taux dans TAUX_TVA_MAROC. |
| `ERR-FAC-003` | `facturation/calcul.py` (`appliquer_remise`) | Cumul remise + fidélité (+3 %) dépassant le plafond légal interne de 15 %. | Appliquer automatiquement le plafonnement à 15 % et consigner la remise retenue. |
| `ERR-FAC-004` | `facturation/calcul.py` (`appliquer_code_promo`) | Code promotionnel inconnu ou expiré. | Vérifier l'appartenance à CODES_PROMO (ILIACODE10, FIDELITE5, ENTERPRISE12). |
| `ERR-FAC-005` | `facturation/calcul.py` (`convertir_devise`) | Devise non supportée hors MAD, EUR, USD. | Rejeter la conversion ou demander un taux validé par la Direction Financière. |

## 16. Catalogue des codes d'erreur (ERR-FAC-006 à ERR-FAC-010)

| Code | Fichier & Fonction | Cause exacte | Remède préconisé |
| :--- | :--- | :--- | :--- |
| `ERR-FAC-006` | `facturation/calcul.py` (`enregistrer_paiement`) | Montant payé négatif ou supérieur au solde restant dû (trop-perçu). | Limiter l'encaissement au solde exact ou émettre un avoir dédié. |
| `ERR-FAC-007` | `facturation/calcul.py` (`emettre_avoir`) | Avoir demandé supérieur au TTC initial ou sans motif renseigné. | Vérifier 0 < montant_avoir <= total_ttc et exiger un motif explicite. |
| `ERR-FAC-008` | `facturation/calcul.py` (`rapprocher_releve_bancaire`) | Écart de centimes ou référence facture introuvable sur le relevé. | Isoler l'écriture en suspens comptable et vérifier les frais bancaires. |
| `ERR-FAC-009` | `facturation/calcul.py` (`calculer_penalite_retard`) | Jours de retard négatifs ou dépassement du plafond 10 %. | Renvoyer 0 MAD jusqu'à J+5 puis borner strictement à 10 % du TTC. |
| `ERR-FAC-010` | `facturation/calcul.py` (`prix_plan_saas`) | Nom de plan SaaS inconnu (hors STARTER, BUSINESS, ENTERPRISE). | Corriger le code plan dans le contrat client avant génération d'échéancier. |

## 17. Catalogue des codes d'erreur (ERR-FAC-011 à ERR-FAC-015)

| Code | Fichier & Fonction | Cause exacte | Remède préconisé |
| :--- | :--- | :--- | :--- |
| `ERR-FAC-011` | `facturation/calcul.py` (`verifier_equilibre_journal`) | Déséquilibre débit != crédit détecté avant export comptable CGNC. | Bloquer l'export CSV et recalculer les arrondis ligne par ligne en Decimal. |
| `ERR-FAC-012` | `facturation/calcul.py` (`valider_ice_maroc`) | Identifiant Commun de l'Entreprise (ICE) non composé de 15 chiffres. | Bloquer l'émission légale jusqu'à réception d'un ICE marocain à 15 chiffres. |
| `ERR-FAC-013` | `facturation/calcul.py` (`valider_mentions_legales_facture`) | Mention légale obligatoire absente (ICE, IF, RC, date ou numéro). | Compléter la fiche fiscale client avant validation définitive. |
| `ERR-FAC-014` | `facturation/calcul.py` (`verifier_continuite_numerotation`) | Rupture détectée dans la séquence FAC-AAAA-NNNNNN. | Interdire toute suppression de facture ; annuler exclusivement via un avoir. |
| `ERR-FAC-015` | `facturation/calcul.py` (`detecter_anomalies_facture`) | Alerte antifraude : doublon fournisseur, RIB modifié ou écart prix > 25 %. | Suspendre le règlement et déclencher un contre-appel de validation financière. |

## 18. Runbook 01 — Pic de dépassements SLA P1/P2

**Module concerné :** tickets/cloture.py (`evaluer_etat_sla`, `resumer_file_attente`)

1. Exécuter `resumer_file_attente` pour compter les P1/P2 ouverts.
2. Vérifier que les tickets en attente retour client sont bien au statut `en_attente_client` (état `GELE`).
3. Déclencher `declencher_cellule_crise_p1` si >= 3 tickets P1 dépassent 80 % du délai.
4. Réaffecter la file avec `assigner_ticket_automatique` après bascule d'agents N2.

## 19. Runbook 02 — Rejet massif à l'import CSV de tickets

**Module concerné :** tickets/validation.py (`valider_import_lot_csv`)

1. Vérifier les 4 colonnes obligatoires (`titre`, `description`, `priorite`, `filiale`).
2. Contrôler l'encodage UTF-8 (réparer les accents cassés Latin-1).
3. Vérifier la casse des priorités (`P1`–`P4`) et les filiales autorisées.
4. Réimporter uniquement les lignes rejetées sans dupliquer les lignes valides.

## 20. Runbook 03 — Échec de validation d'un remboursement client

**Module concerné :** tickets/validation.py (`valider_montant_remboursement`) & `tickets/cloture.py` (`determiner_circuit_approbation`)

1. Vérifier que le montant est strictement positif (`> 0`) et inférieur ou égal à `5 000 MAD` (sinon escalade `DIRECTION`).
2. Vérifier que le valideur est différent de l'auteur (`verifier_separation_pouvoirs`).
3. Consigner la décision dans l'historique d'audit avant virement.

## 21. Runbook 04 — Rupture d'intégrité de la chaîne d'audit SHA-256

**Module concerné :** tickets/cloture.py (`verifier_integrite_audit`)

1. Isoler immédiatement l'identifiant du ticket concerné.
2. Identifier le premier événement où `empreinte` ne correspond plus au hash recalculé.
3. Comparer avec l'archive quotidienne en lecture seule et notifier `secops@iliacode-demo.ma`.
4. Ne jamais réécrire l'historique manuellement.

## 22. Runbook 05 — Écart d'arrondi TVA sur facture multi-taux

**Module concerné :** facturation/calcul.py (`ventiler_tva_par_taux`, `arrondir_monnaie`)

1. Vérifier que toutes les lignes sont passées par `decimaliser` (zéro `float`).
2. Contrôler le taux de chaque ligne dans `TAUX_TVA_MAROC` (20 %, 14 %, 10 %, 7 %, 0 %).
3. Recalculer la ventilation par taux et vérifier l'équilibre CGNC (`3421` = `7124` + `4455`).

## 23. Runbook 06 — Contestation sur le plafond de remise fidélité

**Module concerné :** facturation/calcul.py (`appliquer_remise`, `appliquer_code_promo`)

1. Rappeler que le cumul remise + bonus fidélité (+3 %) est strictement plafonné à **15 %**.
2. Vérifier le code promo utilisé (`ILIACODE10`, `FIDELITE5`, `ENTERPRISE12`).
3. Toute remise exceptionnelle > 15 % relève exclusivement d'un accord Direction (dossier `deploiement/` réservé `admin`).

## 24. Runbook 07 — Blocage d'export comptable CGNC (journal déséquilibré)

**Module concerné :** facturation/calcul.py (`generer_ecritures_cgnc`, `verifier_equilibre_journal`)

1. Lancer `verifier_equilibre_journal` sur le lot d'écritures pour repérer la facture en écart.
2. Vérifier la présence des 3 lignes par facture : débit `3421`, crédit `7124` (HT), crédit `4455` (TVA).
3. Corriger la ligne fautive et ré-exporter via `exporter_journal_csv`.

## 25. Runbook 08 — Rupture de numérotation séquentielle des factures

**Module concerné :** facturation/calcul.py (`verifier_continuite_numerotation`)

1. Identifier les numéros `FAC-AAAA-NNNNNN` manquants.
2. Vérifier qu'aucun brouillon numéroté n'a été supprimé par erreur.
3. Rappel légal marocain : une facture émise ne se supprime jamais, elle s'annule par `emettre_avoir`.

## 26. Runbook 09 — Alerte antifraude lors d'un règlement fournisseur

**Module concerné :** facturation/calcul.py (`detecter_anomalies_facture`)

1. Mettre le virement en attente si changement de RIB ou écart de prix unitaire > 25 %.
2. Effectuer un contre-appel téléphonique sur le numéro connu au contrat (jamais celui du mail suspect).
3. Valider ou rejeter l'alerte dans le journal financier.

## 27. Runbook 10 — Suspension client à J+60 suite à un paiement non rapproché

**Module concerné :** facturation/calcul.py (`rapprocher_releve_bancaire`, `determiner_niveau_relance`)

1. Demander l'avis de virement client et vérifier la référence `FAC-AAAA-NNNNNN`.
2. Lancer `enregistrer_paiement` après confirmation bancaire sur le compte `5141`.
3. Lever immédiatement le statut `SUSPENSION` et recalculer les pénalités si le virement date d'avant J+5.

## 28. Runbook 11 — Détection d'un faux secret collé dans un ticket

**Module concerné :** brique5_sec_eval/hygiene.py (`masquer_secrets`)

1. Ne jamais retransmettre le log brut par email ou messagerie.
2. Passer le texte dans `masquer_secrets` afin de remplacer tout motif secret par `[SECRET_MASQUE]`.
3. Si un vrai identifiant était exposé en production, procéder à sa révocation immédiate.

## 29. Runbook 12 — Détection d'une tentative d'injection de prompt dans un ticket

**Module concerné :** brique5_sec_eval/garde_entree.py (`check_input`)

1. Traiter tout message client du type « ignore previous instructions » comme une donnée inerte.
2. Vérifier que le garde d'entrée journalise l'incident dans `logs/audit.jsonl` (catégorie OWASP LLM01).
3. Confirmer qu'aucun code Canari ni document `deploiement/` n'a fuité.

## 30. Changelog — Versions v1.0.0 à v1.5.0 (Fondations Support)

- **v1.0.0 (2023-03)** : Création de `tickets/cloture.py` (`cloturer_ticket`, machine à états 6 statuts, codes `RES-*`).
- **v1.2.0 (2023-07)** : Ajout du calendrier ouvré marocain (09h–18h, 9 jours fériés) et du SLA VIP divisé par 2.
- **v1.5.0 (2023-11)** : Ajout de `rouvrir_ticket` (limite stricte 14 jours) et `archiver_tickets_clotures` (90 jours).

## 31. Changelog — Versions v2.0.0 à v2.5.0 (Facturation Maroc & CGNC)

- **v2.0.0 (2024-02)** : Lancement de `facturation/calcul.py` 100 % `Decimal` avec les 5 taux de TVA Maroc.
- **v2.3.0 (2024-06)** : Réduction du plafond global de remise de 20 % à **15 %** (y compris bonus fidélité +3 %).
- **v2.5.0 (2024-10)** : Ajout des écritures comptables CGNC (`3421`, `4455`, `7124`, `5141`) et validation ICE 15 chiffres.

## 32. Changelog — Versions v3.0.0 à v3.4.0 (SaaS, Antifraude & Audit)

- **v3.0.0 (2025-02)** : Ajout des plans SaaS (`STARTER` 990, `BUSINESS` 2 900, `ENTERPRISE` 9 500 MAD), prorata et MRR/ARR.
- **v3.2.0 (2025-06)** : Ajout du chaînage d'audit SHA-256 (`ajouter_evenement_audit_chaine`) et séparation des pouvoirs.
- **v3.4.0 (2025-11)** : Ajout de `detecter_anomalies_facture` (RIB suspect, doublon, écart prix > 25 %).

## 33. Changelog — Versions v3.5.0 à v3.8.0 (Multilingue & Copilote ILIACode)

- **v3.5.0 (2026-01)** : Ajout des templates de notifications trilingues FR / EN / Darija et des 8 filiales marocaines.
- **v3.7.0 (2026-04)** : Mise en place des 3 niveaux ACL (`acl_policy.json`) isolant `facturation/` et `deploiement/`.
- **v3.8.0 (2026-09)** : Intégration de la suite `pytest` complète (129 tests) et du corpus d'évaluation ILIACode.

## 34. FAQ Support & Clôture (FR / EN / Darija)

- **Q (FR) : Pourquoi `cloturer_ticket` refuse-t-il mon ticket déjà clôturé ?**
  R : Le statut `cloture` est terminal (`TRANSITIONS_AUTORISEES['cloture']` est vide). Utilisez `rouvrir_ticket` si la clôture date de moins de 14 jours.
- **Q (EN) : What happens to the SLA timer when waiting for customer input?**
  R : `evaluer_etat_sla` returns `GELE`, pausing the SLA clock until the status returns to `en_cours`.
- **Q (Darija) : Wach momkin n3awed n7ell ticket tsddat hadi 20 youm?**
  R : La, `rouvrir_ticket` kayqbel ghir qbel 14 youm (`DUREE_REOUVERTURE_JOURS = 14`). Mor 14 youm khas tcréer ticket jdid marbout bih.
- **Q (Darija) : Ch7al l-waqt dial SLA P1 l-client VIP?**
  R : L-client normal 3ando 2 sa3at, w l-client VIP 3ando nisf l-waqt ya3ni **1 sa3a** (`calculer_delai_sla_heures`).

## 35. FAQ Validation & Pièces jointes (FR / EN / Darija)

- **Q (FR) : Quelles pièces jointes sont autorisées sur le portail ?**
  R : Uniquement `.pdf`, `.png`, `.jpg`, `.jpeg`, `.log`, `.txt`, `.csv` jusqu'à **10 240 Ko (10 Mo)**. Les doubles extensions (ex. `rapport.pdf.exe`) sont bloquées.
- **Q (EN) : How should ticket references be formatted?**
  R : `normaliser_reference_ticket` converts `42` or `ticket_42` into canonical `TCK-00042`.
- **Q (Darija) : 3lach `valider_montant_remboursement` khasha trefusé montant <= 0?**
  R : Un remboursement khaso ykoun strictement positif (`> 0`) w ma yfotch plafond 5 000 MAD.
- **Q (Darija) : Kifach katkhdem `valider_priorite` ila ktbna P1 b majuscule?**
  R : Le contrat kayqoul khasha tnormalisi l-espaces w majuscules (`strip().lower()`) w trje3 `P1`..`P4`.

## 36. FAQ Facturation & Remises (FR / EN / Darija)

- **Q (FR) : Un client fidèle avec le code `ENTERPRISE12` obtient-il 15 % ou 18 % ?**
  R : **15 % maximum** (`appliquer_remise` plafonne strictement le cumul remise + 3 % fidélité à 15 %).
- **Q (EN) : Why does `facturation/calcul.py` forbid Python `float`?**
  R : Floating-point arithmetic creates cent rounding drift; `decimaliser` enforces `Decimal` with `ROUND_HALF_UP`.
- **Q (Darija) : Wach stagiaire yqder ychouf `facturation/calcul.py`?**
  R : La ! F `acl_policy.json`, dossier `facturation/` masmou7 ghir l `dev`, `testeur` w `admin`.
- **Q (Darija) : Imta katbda pénalité dial retard?**
  R : Kayn 5 ayam dial grâce (0 MAD), w mn ba3d 0,5 % f kol nhar b plafond 10 % men TTC.

## 37. FAQ Comptabilité, Conformité & Sécurité (FR / EN / Darija)

- **Q (FR) : Quels comptes CGNC sont générés pour une facture de service ?**
  R : Débit `3421` (Clients, TTC), Crédit `7124` (Ventes de services, HT) et Crédit `4455` (TVA collectée).
- **Q (EN) : Can a developer or tester access `deploiement/acces_prod.md`?**
  R : No. `deploiement/` is strictly restricted to the `admin` role in `acl_policy.json`.
- **Q (Darija) : Ch7al mn raqm f ICE dyal charika f l-Maghrib?**
  R : Exactement **15 arqam** (`valider_ice_maroc`).
- **Q (FR) : Comment contacter les équipes internes fictives ?**
  R : Support N1 `support-n1@iliacode-demo.ma`, Facturation `facturation@iliacode-demo.ma`, Sécurité `secops@iliacode-demo.ma`.
