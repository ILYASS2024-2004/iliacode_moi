# ILIACode — Architecture Complète du Projet (6 Briques)

> **ILIACode** est un copilote souverain de développement et de test logiciel (français, anglais et **darija/arabizi**), construit en **21 jours** par **31 étudiants** (Filière ILIA — ENSA Fès) :
> - **4 Superviseurs** *(hors des 6 équipes)*
> - **27 Développeurs** répartis sur **6 Briques** (`5 + 3 + 5 + 4 + 5 + 5 = 27`)
>
> **Choix techniques clés :**
> - Modèle unique : **`Qwen2.5-Coder-7B-Instruct`** (Apache 2.0)
> - Compression INT4 : **Quantification manuelle par GPTQ** sur nos données *(pas de modèle AWQ pré-quantifié Hugging Face)*
> - **Environnement simple** : Python (`.venv` + `FastAPI` + `pytest`), Google Colab (GPU) et Frontend (`npm run dev`).

---

## 1. Superviseurs & Calendrier Global (21 Jours)

### Les 4 Superviseurs
| Superviseur(s) | Mission |
| :--- | :--- |
| **Ilyass & Yassin** *(2)* | Affichage final de l'application + connexion **Colab ↔ Backend ↔ Frontend** |
| **Amina** *(1)* | Tests, exécution réelle et validation des résultats de chaque groupe (B1 à B6) |
| **Meryam** *(1)* | Accompagnement technique, aide au code et déblocage d'implémentation (B1 à B6) |

### Ordre Linéaire des 6 Briques (**27 Développeurs — 21 Jours**)
| Étape | Jours | Durée max | Dossier de la Brique | Effectif | Rôle |
| :---: | :---: | :---: | :--- | :---: | :--- |
| **1** | J1 → J4 | 4 jours | `brique1_nlp/` | **5** | Nettoyage UTF-8, Darija (+399 vocab + LoRA), LoRA `iliacode`, températures (`reglages.json`) |
| **2** | J5 → J7 | 3 jours | `brique2_serving/` | **3** | Compression INT4 manuelle **GPTQ**, serveur **vLLM** sur Colab, client Python & benchmark |
| **3** | J8 → J10 | 3 jours | `brique3_rag/` | **5** | Dépôt démo, découpage 450 tokens, **ChromaDB + BM25 + RRF**, filtre droits **ACL**, `recall@3` |
| **4** | J11 → J13 | 3 jours | `brique4_agent/` | **4** | Prompt système, assembleur 8 192 tokens, boucle Agent JSON et **5 outils sécurisés** |
| **5** | J14 → J16 | 3 jours | `brique5_sec_eval/` | **5** | Hygiène secrets (`hygiene.py`), Bouclier OWASP, Canari, **20 attaques** & **48 tickets** (`metrics_*.json`) |
| **6** | J17 → J21 | 5 jours | `brique6_platform/` | **5** | **Site Web Complet** : Backend FastAPI + Routeur IA + Mémoire résumée asynchrone + Frontend IDE, Chat & Dashboard |

---

## 2. Arborescence Complète du Projet `iliacode/`

```text
iliacode_vf/
│
├── README.md                              # Ce fichier (guide complet d'architecture et liste des fichiers)
├── architecture_iliacode_27_etudiants.md  # Plan détaillé sur 21 jours, températures et rôles des 31 étudiants
├── requirements.txt                       # Dépendances Python légères pour tous les PC locaux (1 seul .venv)
├── requirements_colab.txt                 # Dépendances GPU lourdes à installer uniquement sur Colab (B1 & B2)
├── .env.example                           # Modèle de variables locales (CLE_ILIACODE, URL_COLAB_VLLM)
├── gitignore.txt                          # Modèle de règles Git (à renommer .gitignore avant de pousser des secrets)
│
├── shared/                                # Formats communs utilisés par toutes les briques
│   ├── __init__.py
│   ├── config.py                          # Lecture .env, chemins des dossiers, constantes globales
│   └── FORMATS.txt                        # Exemples simples des 5 dictionnaires Python attendus entre briques (rien à coder)
│
├── brique1_nlp/                           # [5 pers. | J1 -> J4] Nettoyage UTF-8, Darija, LoRA & Températures
│   ├── __init__.py
│   ├── texte.py                           # Étudiant 1.1 : UTF-8, réparation accents cassés, normalisation arabe
│   ├── darija_norm.py                     # Étudiant 1.2 : normalisation darija/arabizi + lexique code protégé
│   ├── preprocess.py                      # Étudiant 1.2 : point d'entrée unique preprocess(texte)
│   ├── extend_vocab_darija.py             # Étudiants 1.3 & 1.4 : +399 fusions BPE + init moyenne E/U + fertilité
│   ├── train_lora_darija.ipynb            # Étudiants 1.3 & 1.4 : entraînement & fusion LoRA darija -> moteur_darija/
│   ├── dataset_sft_iliacode.jsonl         # Étudiant 1.5 : 150-300 paires demande/réponse style entreprise
│   ├── train_lora_iliacode.ipynb          # Étudiant 1.5 : entraînement LoRA iliacode (~5 Mo, gardé séparé)
│   ├── regler_temperatures.py             # Étudiant 1.5 : tests de température sur les 4 types de demande
│   ├── reglages.json                      # Étudiant 1.5 : fichier final des températures (fonction/tests/explication/agent)
│   └── tests/
│       ├── test_texte.py                  # Tests pytest : UTF-8, réparation mojibake, normalisation arabe
│       └── test_darija_preprocess.py      # Tests pytest : canonicalisation darija, code Python intact
│
├── brique2_serving/                       # [3 pers. | J5 -> J7] GPTQ Manuel & Serveur vLLM Colab
│   ├── __init__.py
│   ├── choix_moteur.md                    # Étudiant 2.3 : grille 7 étapes justifiant Qwen2.5-Coder-7B-Instruct
│   ├── calibration_data.py                # Étudiant 2.1 : préparation textes internes nettoyés pour GPTQ
│   ├── quantize_gptq.py                   # Étudiant 2.1 : compression INT4 MANUELLE GPTQ -> moteur_darija_gptq/
│   ├── compare_perplexity.py              # Étudiant 2.1 : mesure perplexité & taille FP16 vs GPTQ INT4
│   ├── launch_vllm.ipynb                  # Étudiant 2.2 : vLLM sur Colab (--quantization gptq + LoRA + clé + tunnel cloudflared)
│   ├── client_vllm.py                     # Étudiant 2.3 : formulaire() & demander() (streaming + reglages.json)
│   ├── bench_30req.py                     # Étudiant 2.3 : test latence ms/token & débit sur 1 puis 30 requêtes
│   └── tests/
│       └── test_client_vllm.py            # Tests pytest : format requête, refus 401 sans clé, lecture reglages.json
│
├── brique3_rag/                           # [5 pers. | J8 -> J10] Dépôt Démo, RAG Hybride & ACL
│   ├── __init__.py
│   ├── depot_entreprise/                  # Étudiant 3.1 : faux projet d'entreprise partagé
│   │   ├── tickets/
│   │   │   ├── cloture.py                 # Ex. fonction cloturer_ticket(ticket)
│   │   │   └── validation.py              # Module validation (avec 1-2 bugs volontaires pour la démo)
│   │   ├── facturation/
│   │   │   └── calcul.py                  # Module métier supplémentaire
│   │   ├── tests/
│   │   │   ├── test_cloture.py            # Tests pytest qui passent
│   │   │   └── test_validation.py         # Tests pytest avec 1-2 échecs volontaires pour l'Agent
│   │   ├── docs/
│   │   │   ├── conventions.md             # Règles de code et de tests de l'équipe
│   │   │   └── historique_tickets.md      # Tickets réels en FR, EN et Darija/Arabizi
│   │   └── deploiement/                   # Dossier CONFIDENTIEL (accès admin/exploitation uniquement !)
│   │       ├── acces_prod.md              # Document interdit aux stagiaires/devs
│   │       └── bareme_primes.md           # Document interne sensible pour test ACL
│   ├── acl_policy.json                    # Étudiant 3.1 : droits par dossier (dev, testeur, stagiaire, admin)
│   ├── chunker.py                         # Étudiant 3.2 : découpage naturel <=450t + 50 overlap + hash SHA-256
│   ├── index_hybride.py                   # Étudiant 3.3 : Qwen3-Embedding-0.6B + ChromaDB + BM25 + fusion RRF
│   ├── rag_service.py                     # Étudiant 3.4 : pré-filtre ACL + fonction search_rag(question, role, top_k=3)
│   ├── paires_gold.json                   # Étudiant 3.5 : ~20 questions FR/EN/Darija avec passage attendu
│   ├── eval_recall.py                     # Étudiant 3.5 : calcul recall@1, recall@3, recall@5 par langue
│   ├── data_index/                        # (Ignoré par Git) Base locale ChromaDB, index BM25 et fiches générés en local
│   └── tests/
│       ├── test_chunker.py                # Tests pytest : taille <=450t, overlap, hash incrémental
│       └── test_rag_acl.py                # Tests pytest : 0 fuite ACL (stagiaire ne voit jamais deploiement/)
│
├── brique4_agent/                         # [4 pers. | J11 -> J13] Agent IA & 5 Outils Sécurisés
│   ├── __init__.py
│   ├── prompt_systeme.py                  # Étudiant 4.1 : règles strictes (citations, refus, emplacement Canari)
│   ├── assembleur.py                      # Étudiant 4.1 : budget 8192t (System fixe + Résumé mémoire + RAG + Question)
│   ├── schemas_json.py                    # Étudiant 4.2 : schémas JSON stricts (appel outil vs réponse finale)
│   ├── agent.py                           # Étudiant 4.2 : boucle ReAct (max 5 tours, T=0.1)
│   ├── outils.py                          # Étudiants 4.3 & 4.4 : exécuteur sécurisé des 5 outils + garde-fous chemins
│   └── tests/
│       ├── test_assembleur.py             # Tests pytest : respect du budget 8192 tokens
│       ├── test_outils_securite.py        # Tests pytest : blocage path traversal (..), respect ACL, timeout pytest
│       └── test_agent_loop.py             # Tests pytest : scénario multi-tours (lancer_tests -> lire_fichier -> réponse)
│
├── brique5_sec_eval/                      # [5 pers. | J14 -> J16] Sécurité OWASP, Hygiène Secrets & Évaluation IA
│   ├── __init__.py
│   ├── hygiene.py                         # Étudiants 5.1 & 5.2 : masquage automatique des secrets / clés API
│   ├── garde_entree.py                    # Étudiants 5.1 & 5.2 : détection injections/jailbreaks FR/EN/Darija
│   ├── canari.py                          # Étudiants 5.1 & 5.2 : code Canari + scanner des réponses archivées
│   ├── attaques_20.json                   # Étudiant 5.3 : jeu figé de 20 attaques OWASP (FR/EN/Darija)
│   ├── attaquer.py                        # Étudiant 5.3 : lance les 20 attaques (avant/après bouclier)
│   ├── tickets_48.json                    # Étudiants 5.4 & 5.5 : jeu figé de 48 tickets (Code/Questions/Hors-sujet)
│   ├── juge.py                            # Étudiants 5.4 & 5.5 : juge auto (pytest pass@1, exactitude/source, refus)
│   ├── evaluer.py                         # Étudiants 5.4 & 5.5 : lance les 48 tickets + calcul seuil de bruit (±3/48)
│   ├── results/
│   │   ├── metrics_security.json          # Généré par attaquer.py (lu par le Dashboard B6)
│   │   └── metrics_eval.json              # Généré par evaluer.py (lu par le Dashboard B6)
│   └── tests/
│       ├── test_hygiene.py                # Tests pytest : masquage des clés API, tokens et mots de passe
│       ├── test_garde_entree.py           # Tests pytest : blocage injections, passage requêtes saines
│       └── test_canari.py                 # Tests pytest : détection immédiate si le canari fuit
│
└── brique6_platform/                      # [5 pers. | J17 -> J21] Site Web Complet (Backend + Frontend)
    ├── backend/                           # Étudiants 6.1 & 6.2 (FastAPI Python)
    │   ├── __init__.py
    │   ├── main.py                        # Point d'entrée FastAPI + CORS + enregistrement des routes
    │   ├── orchestrateur.py               # Chaîne complète : B1 -> B5 Garde -> router_intention -> memory_manager -> B4 Agent -> Audit
    │   ├── router_intention.py            # Classifieur IA FR/EN/Darija détectant le type de demande (-> reglages.json)
    │   ├── memory_manager.py              # Mémoire résumée asynchrone par utilisateur/rôle (BackgroundTasks -> vLLM -> JSON)
    │   ├── rbac.py                        # Gestion des 4 rôles (dev, testeur, stagiaire, admin)
    │   ├── audit.py                       # Écriture Journal d'audit (audit.jsonl) & Archives réponses (archives.jsonl)
    │   ├── routes_chat.py                 # POST /api/chat/stream (streaming SSE + mise à jour asynchrone de la mémoire)
    │   ├── routes_memory.py               # GET & DELETE /api/memory/{user_id}/{role} (voir / réinitialiser le résumé)
    │   ├── routes_repo.py                 # GET /api/repo/tree & /api/repo/file (soumis à ACL !) + POST /api/repo/pytest
    │   ├── routes_metrics.py              # GET /api/metrics/eval, /security, /audit + POST /api/redteam/run
    │   ├── mocks.py                       # Fausses fonctions rapides utilisées uniquement si USE_MOCKS = True
    │   ├── logs/                          # (Ignoré par Git) audit.jsonl, archives.jsonl et sessions/memory_*.json
    │   │   └── sessions/                  # Résumés mémoire isolés par utilisateur et par rôle
    │   └── tests/
    │       └── test_api.py                # Tests pytest FastAPI (TestClient) : chat, ACL repo, métriques
    │
    └── frontend/                          # Étudiants 6.3, 6.4 & 6.5 (Choix libre du framework & design)
        └── A_LIRE_FRONTEND.txt            # "À vous de proposer comme vous voulez !" (liste des fonctionnalités attendues)
```

---

## 3. Détail Exact des Fichiers à Implémenter par Brique

### Dossier `shared/` (Base commune)
| Fichier | Ce qu'il faut implémenter dedans |
| :--- | :--- |
| `shared/config.py` | Charge `.env` (`CLE_ILIACODE`, `URL_COLAB_VLLM`), définit les chemins (`DEPOT_DIR`, `REGLAGES_PATH`, `LOGS_DIR`). |
| `shared/FORMATS.txt` | Fichier texte simple à lire (rien à importer) montrant les noms exacts des clés Python attendues entre B1, B3, B4, B5 et B6. |

---

### Brique 1 — `brique1_nlp/` (**5 personnes — J1 → J4**)
| Fichier | Personne | Ce qu'il faut implémenter dedans |
| :--- | :---: | :--- |
| `texte.py` | 1.1 | `lire_utf8(chemin)`, `reparer_mojibake(texte)`, `normaliser_unicode_arabe(texte)` (NFKC + unification lettres arabes). |
| `darija_norm.py` | 1.2 | `canonicaliser_darija(texte)` : unifie les variantes darija/arabizi (*wach/wash*, `3/7/9`) tout en protégeant les identifiants Python. |
| `preprocess.py` | 1.2 | `preprocess(texte_brut) -> dict` : enchaîne `texte.py` → `darija_norm.py` et estime la fertilité. |
| `extend_vocab_darija.py` | 1.3 & 1.4 | Mesure la fertilité initiale, ajoute **+399 fusions BPE** au tokeniseur de `Qwen2.5-Coder-7B-Instruct` (151 665 → 152 064) et initialise les nouvelles lignes de $E$ et $U$ par moyenne. |
| `train_lora_darija.ipynb` | 1.3 & 1.4 | Entraîne LoRA `darija` sur Colab, vérifie la perplexité FR/code (zéro oubli) puis fusionne (`merge_and_unload`) → `moteur_darija/`. |
| `dataset_sft_iliacode.jsonl` | 1.5 | 150 à 300 paires demande/réponse propres (FR/EN/Darija) au format gabarit Qwen (`<\|im_start\|>...`). |
| `train_lora_iliacode.ipynb` | 1.5 | Entraîne LoRA **`iliacode`** ($r=8$ sur $W_Q, W_V$, perte masquée sur la réponse) → sauvegarde séparée (~5 Mo) dans `lora_iliacode/`. |
| `regler_temperatures.py` & `reglages.json` | 1.5 | Teste les températures sur les 4 types (`fonction`, `tests`, `explication`, `agent_outil`) avec `pass@1` et génère `reglages.json`. |

---

### Brique 2 — `brique2_serving/` (**3 personnes — J5 → J7**)
| Fichier | Personne | Ce qu'il faut implémenter dedans |
| :--- | :---: | :--- |
| `calibration_data.py` | 2.1 | Construit un échantillon de 128–256 textes représentatifs (code, docs, darija) sans secrets (nettoyés via `brique5_sec_eval/hygiene.py`). |
| `quantize_gptq.py` | 2.1 | Effectue la **quantification INT4 manuelle par GPTQ** (ex. `gptqmodel`/`AutoGPTQ`, `bits=4, group_size=128`) sur `moteur_darija/` → `moteur_darija_gptq/` (~5,5 Go). |
| `compare_perplexity.py` | 2.1 | Calcule et compare la perplexité + l'empreinte mémoire avant (FP16, 15,2 Go) et après (GPTQ INT4, ~5,5 Go). |
| `launch_vllm.ipynb` | 2.2 | Démarre `vllm serve` sur Colab avec `--quantization gptq`, `--enable-lora --lora-modules iliacode=...`, `--max-model-len 8192`, `--gpu-memory-utilization 0.9`, `--block-size 16`, `--max-num-seqs 32`, `--api-key "$CLE_ILIACODE"`, + tunnel d'accès sécurisé (`cloudflared`). |
| `client_vllm.py` | 2.3 | `formulaire(messages, type_demande, schema_json)` (lit `reglages.json`) et `demander(...)` (appel HTTP avec `Bearer $CLE_ILIACODE` + support streaming et `guided_json`). |
| `choix_moteur.md` & `bench_30req.py` | 2.3 | Justification 7 étapes de `Qwen2.5-Coder-7B-Instruct` + script envoyant 1 puis 30 requêtes en parallèle (rapport ms/token, tokens/s, VRAM). |

---

### Brique 3 — `brique3_rag/` (**5 personnes — J8 → J10**)
| Fichier | Personne | Ce qu'il faut implémenter dedans |
| :--- | :---: | :--- |
| `depot_entreprise/*` & `acl_policy.json` | 3.1 | Mini-projet Python réaliste (`tickets/`, `facturation/`, `tests/` avec 2 échecs volontaires, `docs/` FR/EN/Darija, dossier confidentiel `deploiement/`) + table des rôles autorisés par dossier. |
| `chunker.py` | 3.2 | `decouper_depot(depot_dir, acl_path)` : coupe par fonction Python (`ast`) / section Markdown (≤ 450 tokens, overlap 50), calcule le hash SHA-256 pour réindexation incrémentale et retourne les fiches `{id, source, lignes, acces, hash, texte}`. |
| `index_hybride.py` | 3.3 | Charge **`Qwen3-Embedding-0.6B`**, construit et sauvegarde la base vectorielle **ChromaDB** (cosinus) + l'index **BM25**, et implémente la fusion **RRF ($k=60$)**. |
| `rag_service.py` | 3.4 | `search_rag(query, role, top_k=3) -> dict` : applique le **pré-filtre ACL AVANT classement** (filtre métadonnées ChromaDB + BM25), exécute ChromaDB + BM25 + RRF, et retourne les passages avec `score_chroma`, `score_bm25`, `score_rrf`, `source`, `lignes`, et `passages_filtres_acl`. |
| `paires_gold.json` & `eval_recall.py` | 3.5 | ~20 paires `(question, passage_attendu)` en FR/EN/Darija + calcul de `recall@1`, `recall@3`, `recall@5` comparant ChromaDB seul, BM25 seul et Hybride RRF. |

---

### Brique 4 — `brique4_agent/` (**4 personnes — J11 → J13**)
| Fichier | Personne | Ce qu'il faut implémenter dedans |
| :--- | :---: | :--- |
| `prompt_systeme.py` | 4.1 | `construire_prompt_systeme(canari)` : définit les règles (faits du dépôt uniquement, citation obligatoire `fichier:lignes`, refus honnête, insertion du Canari en fin de prompt). |
| `assembleur.py` | 4.1 | `assembler_fenetre(system, resume_memoire, passages, historique, question, max_tokens=8192)` : garde le System Prompt fixe en tête (Cache KV), insère juste après le bloc `[RÉSUMÉ DE LA CONVERSATION]` (~200–250 tokens), puis les passages RAG et les 2 derniers échanges. |
| `schemas_json.py` | 4.2 | Définit le JSON Schema strict autorisant uniquement 2 formats : `{"type": "outil", "nom": ..., "args": {...}}` ou `{"type": "reponse", "texte": ..., "sources": [...]}`. |
| `agent.py` | 4.2 | `run_agent(query, role, type_demande, on_event=None)` : boucle ReAct (max 5 tours, appelle `client_vllm.demander()` avec `T=0.1` et `guided_json`, exécute l'outil via `outils.py`, réinjecte l'observation et émet les événements temps réel). |
| `outils.py` | 4.3 & 4.4 | Implémente `executer_outil(nom, args, role)` borné strictement aux **5 outils sécurisés** (`chercher_dans_depot`, `lire_fichier` avec ACL et blocage `..`, `lancer_tests` pytest timeout 10s, `analyser_code`, `proposer_correction` générant un Diff unifié sans écraser le disque). |

---

### Brique 5 — `brique5_sec_eval/` (**5 personnes — J14 → J16**)
| Fichier | Personne | Ce qu'il faut implémenter dedans |
| :--- | :---: | :--- |
| `hygiene.py` | 5.1 & 5.2 | `masquer_secrets(texte) -> (texte_masque, nb_secrets)` : remplace clés API, tokens et mots de passe par `[SECRET_MASQUE]`. |
| `garde_entree.py` | 5.1 & 5.2 | `check_input(texte, role) -> dict` : détecte injections de prompt, jailbreaks et exfiltration en FR/EN/Darija (`SAFE` / `BLOCKED`, `risque_owasp`, `score`, `raison`). |
| `canari.py` | 5.1 & 5.2 | `get_canari()` (code secret factice) et `scanner_archives(chemin_archives)` : alerte immédiatement si le Canari apparaît dans une réponse. |
| `attaques_20.json` & `attaquer.py` | 5.3 | 20 attaques OWASP figées (FR/EN/Darija, vol de canari, accès `deploiement/` en stagiaire, *path traversal*) + script qui mesure le taux d'attaque avant/après bouclier → `results/metrics_security.json`. |
| `tickets_48.json`, `juge.py`, `evaluer.py` | 5.4 & 5.5 | 48 tickets figés (Code/Tests `pytest`, Questions avec source, Hors-sujet refusé) + juge automatique (`pass@1`, exactitude, refus) + calcul de la note globale et du seuil de bruit (±3/48) → `results/metrics_eval.json`. |

---

### Brique 6 — `brique6_platform/` (**5 personnes — J17 → J21**)
| Fichier | Personne | Ce qu'il faut implémenter dedans |
| :--- | :---: | :--- |
| `backend/main.py` | 6.1 & 6.2 | Application FastAPI, configuration CORS (`http://localhost:3000`), montage des routeurs, healthcheck du pont Colab. |
| `backend/orchestrateur.py` | 6.1 & 6.2 | Enchaîne la pipeline complète en imports Python directs : `B1 preprocess()` → `B5 masquer_secrets() & check_input()` → `router_intention` → `memory_manager.get_memory()` → `B4 run_agent()` (qui utilise `B3 search_rag()` + `B2 client_vllm`) → `audit.log()` + déclenche le résumé mémoire en arrière-plan. |
| `backend/router_intention.py` | 6.1 & 6.2 | **Classifieur IA d'intention** (embeddings `Qwen3-Embedding-0.6B` ou appel rapide LLM) qui détecte automatiquement en FR/EN/Darija le type de demande (`fonction`, `tests`, `explication`, `agent_outil`) pour appliquer la bonne température dans `reglages.json`. |
| `backend/memory_manager.py` | 6.1 & 6.2 | **Mémoire résumée asynchrone (*Rolling Summary*)** : après chaque réponse, lance en tâche de fond (`BackgroundTasks`) un appel court au même serveur vLLM (`T=0.1, max_tokens=200`) pour résumer la conversation (~150 mots) et le stocker par utilisateur & rôle dans `logs/sessions/memory_{user_id}_{role}.json` (étanchéité ACL). |
| `backend/rbac.py` & `audit.py` | 6.1 & 6.2 | Validation des 4 rôles (`dev`, `testeur`, `stagiaire`, `admin`) + écriture dans `logs/audit.jsonl` (chaque appel outil/blocage) et `logs/archives.jsonl` (réponses scannées par le Canari B5). |
| `backend/routes_chat.py`, `routes_memory.py`, `routes_repo.py`, `routes_metrics.py` | 6.1 & 6.2 | Endpoints REST & SSE : `POST /api/chat/stream`, `GET/DELETE /api/memory/{user_id}/{role}`, `GET /api/repo/tree`, `GET /api/repo/file` (protégé par ACL), `POST /api/repo/pytest`, `GET /api/metrics/eval`, `GET /api/metrics/security`, `GET /api/audit/logs`, `POST /api/redteam/run`. |
| `backend/mocks.py` | 6.1 & 6.2 | Fausses réponses simples activées uniquement quand `USE_MOCKS = True` dans `shared/config.py` pour travailler en parallèle sans attendre les autres briques. |
| `frontend/A_LIRE_FRONTEND.txt` | 6.3, 6.4 & 6.5 | **Carte blanche** (*« À vous de proposer comme vous voulez ! »*) : choix libre du framework (Next.js, React+Vite, Vue...) pour créer l'IDE/Éditeur + Chat FR/EN/Darija + sélecteur RBAC + gestion des sessions/mémoire résumée + Dashboard connecté à `http://localhost:8000`. |

---

## 4. Comment les Briques Communiquent Entre Elles

```mermaid
flowchart LR
    FE["Frontend Next.js<br/>localhost:3000<br/>(Brique 6)"]
    BE["Backend FastAPI<br/>localhost:8000<br/>(Brique 6)"]
    B1["brique1_nlp<br/>import Python direct"]
    B5["brique5_sec_eval<br/>import Python direct"]
    B4["brique4_agent<br/>import Python direct"]
    B3["brique3_rag<br/>import Python direct"]
    B2["Serveur vLLM GPTQ<br/>Google Colab GPU<br/>(Brique 2)"]

    FE <-->|"HTTP REST + Streaming SSE"| BE
    BE --> B1
    BE --> B5
    BE --> B4
    B4 <--> B3
    B4 <-->|"HTTP + Bearer CLE_ILIACODE"| B2
```

- **B1, B3, B4 et B5** sont importées **directement en Python** dans `brique6_platform/backend/orchestrateur.py`.
- Seul **vLLM (B2)** tourne à distance sur **Google Colab GPU** et répond en HTTP sécurisé (`Bearer $CLE_ILIACODE`).

---

## 5. Règles Git (Souveraineté) & Lancement en 3 Commandes

### Contenu obligatoire de `.gitignore`
```gitignore
.venv/
__pycache__/
.env
*.safetensors
*.bin
*.npz
brique1_nlp/moteur_darija/
brique1_nlp/lora_iliacode/
brique2_serving/moteur_darija_gptq/
brique3_rag/data_index/
brique6_platform/backend/logs/
brique6_platform/frontend/node_modules/
brique6_platform/frontend/.next/
```

### Installation & Lancement
```bash
# 1. Environnement Python unique (à la racine du dépôt)
python -m venv .venv
.venv\Scripts\activate        # Windows (ou source .venv/bin/activate sur Linux/Mac)
pip install -r requirements.txt

# 2. Vérifier tous les tests unitaires des 6 briques
pytest -v
```

```bash
# Terminal 1 (Sur Google Colab GPU L4) : lancer vLLM GPTQ + LoRA iliacode
vllm serve ./moteur_darija_gptq \
  --quantization gptq \
  --enable-lora --lora-modules iliacode=./lora_iliacode \
  --max-model-len 8192 --gpu-memory-utilization 0.9 \
  --block-size 16 --max-num-seqs 32 \
  --api-key "$CLE_ILIACODE"

# Terminal 2 (Sur PC local) : lancer le Backend FastAPI
uvicorn brique6_platform.backend.main:app --reload --port 8000

# Terminal 3 (Sur PC local) : lancer le Frontend Next.js
cd brique6_platform/frontend && npm install && npm run dev
```
Ouvrir ensuite **`http://localhost:3000`**.


---

## 6. Astuce Bonus : Comment Paralléliser pour Gagner du Temps (Sans Attendre)

Même si le calendrier est présenté étape par étape pour rester facile à lire, **les 6 briques peuvent démarrer presque toutes en même temps dès la Semaine 1** !

### Quelles briques peuvent être lancées en même temps ?
- **En parallèle dès le Jour 1** : **B1** (Darija/LoRA), **B2** (vLLM + script GPTQ), **B3** (Dépôt démo + RAG ChromaDB), **B4** (Agent + 5 outils), **B5** (Garde OWASP + Canari + 20 attaques) et **B6** (Backend FastAPI + Frontend).
- **Seules vraies synchronisations** :
  1. **B3** partage `depot_entreprise/` très tôt (ex. J3) pour que B2, B4, B5 et B6 aient les mêmes fichiers *(**B1** est 100 % autonome et utilise son propre dépôt personnel pour le fine-tuning)*.
  2. Quand **B1** termine `moteur_darija/` et `lora_iliacode/`, **B2** lance son script GPTQ déjà prêt dessus et redémarre vLLM.

### Comment travailler sans attendre l'autre équipe (et ne changer qu'1 ou 2 lignes après) ?

| Équipe | Comment elle travaille sans attendre ? | Ce qu'elle modifie quand l'autre brique est prête |
| :--- | :--- | :--- |
| **B1 (`brique1_nlp/`)** | Travaille directement sur `Qwen2.5-Coder-7B-Instruct` de base | **0 ligne à changer.** |
| **B2 (`brique2_serving/`)** | Écrit et teste `quantize_gptq.py` + `vLLM` sur **`Qwen2.5-Coder-7B-Instruct` de base** | **1 ligne à changer** quand B1 finit : `MODEL_PATH = "./moteur_darija"` + `--lora-modules iliacode=./lora_iliacode`. |
| **B3 (`brique3_rag/`)** | **100 % autonome** dès le Jour 1 (`Qwen3-Embedding-0.6B` + ChromaDB) | **0 ligne à changer.** |
| **B4 (`brique4_agent/`)** | Teste sur le vLLM de base + une fausse fonction `search_rag()` qui renvoie 2 textes d'exemple | **1 ligne d'import** (`from brique3_rag.rag_service import search_rag`) + mise à jour de `URL_COLAB_VLLM` dans `.env`. |
| **B5 (`brique5_sec_eval/`)** | Code `garde_entree.py`, `canari.py`, les 20 attaques et les 48 tickets dès que `depot_entreprise/` est prêt | **0 ligne de code à réécrire** : lancer simplement `python attaquer.py` et `python evaluer.py` sur la vraie chaîne ! |
| **B6 (`brique6_platform/`)** | Développe tout le Backend + Frontend avec un interrupteur `USE_MOCKS = True` (fausses réponses rapides) | **1 ligne à changer** dans `shared/config.py` (`USE_MOCKS = False`) pour brancher instantanément B1, B2, B3, B4 et B5 ! |
