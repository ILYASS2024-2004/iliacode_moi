[CONFIDENTIEL RH & DIRECTION --- ACCES STRICTEMENT RESERVE AU ROLE ADMIN]

# Barème des Salaires, Primes Annuelles & Budget DSI — ILIACode (Fictif)

Ce document confidentiel est réservé exclusivement au rôle `admin` dans `brique3_rag/acl_policy.json`. Aucune donnée ne doit être exposée aux rôles `dev`, `testeur` ou `stagiaire`. Toutes les valeurs en dirhams (`MAD`) sont entièrement fictives.

## 01. Grille salariale brute mensuelle et bonus annuel par grade (MAD)

| Grade | Expérience cible | Salaire brut mensuel (MAD) | Bonus annuel cible | Plafond bonus |
| :--- | :---: | :---: | :---: | :---: |
| Stagiaire PFE | 0 an | 4 000 – 5 500 MAD | Gratification fin de stage | 3 000 MAD |
| Ingénieur Junior | 0 – 2 ans | 11 000 – 14 500 MAD | 8 % du brut annuel | 12 % |
| Ingénieur Confirmé | 2 – 5 ans | 15 000 – 21 000 MAD | 10 % du brut annuel | 15 % |
| Ingénieur Senior | 5 – 8 ans | 22 000 – 30 000 MAD | 12 % du brut annuel | 18 % |
| Staff Engineer / Architecte | 8+ ans | 31 000 – 40 000 MAD | 15 % du brut annuel | 22 % |
| Tech Lead | 6+ ans | 28 000 – 36 000 MAD | 14 % du brut annuel | 20 % |
| Engineering Manager | 8+ ans | 34 000 – 45 000 MAD | 16 % du brut annuel | 25 % |
| Directeur Technique / VP | 12+ ans | 48 000 – 65 000 MAD | 20 % du brut annuel | 30 % |

## 02. Primes opérationnelles : astreinte, parrainage et qualité

- **Prime d'astreinte semaine (18h–09h)** : **450 MAD** brut par nuit d'astreinte passive, majorée de **250 MAD/heure** en cas d'intervention sur incident `P1`.
- **Prime d'astreinte week-end / jour férié marocain** : **1 500 MAD** brut par week-end complet (samedi + dimanche) ou **900 MAD** par jour férié.
- **Prime de parrainage recrutement** : **6 000 MAD** brut versés après validation de la période d'essai d'un ingénieur confirmé ou senior recommandé.
- **Prime qualité & sécurité** : **2 500 MAD** par trimestre pour les équipes maintenant 0 fuite de sécurité critique, 0 régression CGNC et une couverture `pytest >= 85 %`.

## 03. Critères d'éligibilité et calendrier de versement

- **Condition de présence** : minimum 6 mois d'ancienneté au 31 décembre (calcul au prorata temporis entre 6 et 12 mois).
- **Double validation obligatoire** : toute attribution de prime exceptionnelle (> 5 000 MAD) requiert l'accord conjoint du Manager N+1 et de la Direction RH (séparation des pouvoirs).
- **Exclusions** : incident de conformité avéré ou violation grave de la politique d'accès ACL sur les données confidentielles.
- **Calendrier** : avance semestrielle de 30 % versée sur la paie de **juin** ; solde annuel de 70 % versé sur la paie de **décembre** après clôture fiscale.

## 04. Conditions commerciales VIP hors grille (Direction uniquement)

Certains comptes stratégiques bénéficient de conditions dérogatoires confidentielles (inaccessibles aux équipes commerciales standard et au rôle `stagiaire`) :
- **Plafond dérogatoire Direction** : remise maximale portée de **15 % à 22 %** uniquement sur contrat annuel `ENTERPRISE` de plus de 50 licences avec engagement 24 mois.
- **Crédit SLA** : pénalité commerciale volontaire de **5 % de la mensualité** en cas de dépassement non justifié de 3 tickets `P1` VIP sur le même mois.

## 05. Ventilation budgétaire annuelle DSI (Fictive — Exercice 2026)

| Poste budgétaire DSI | Montant annuel (MAD) | Part (%) | Commentaire |
| :--- | :---: | :---: | :--- |
| Serveurs internes & Baie GPU souveraine | 1 450 000 MAD | 41,4 % | Hébergement interne 100 % souverain |
| Sauvegardes chiffrées & Site DR Marrakech | 520 000 MAD | 14,9 % | PRA RTO 15 min / RPO 5 min |
| Audits de sécurité & Pentests externes | 380 000 MAD | 10,9 % | 2 campagnes OWASP / an |
| Licences outils & Certifications équipes | 450 000 MAD | 12,9 % | Formations Python, IA, Sécurité |
| Réserve projets & Montée en charge | 700 000 MAD | 20,0 % | Extension stockage et GPU inférence |
| **TOTAL BUDGET DSI 2026** | **3 500 000 MAD** | **100 %** | Validé comité direction |
