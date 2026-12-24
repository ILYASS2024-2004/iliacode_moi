# Grille de Choix du Moteur LLM en 7 Etapes — ILIACode

## Modele retenu : `Qwen/Qwen2.5-Coder-7B-Instruct`

| Etape | Critere d'evaluation | Analyse pour `Qwen2.5-Coder-7B-Instruct` | Verdict |
| :---: | :--- | :--- | :---: |
| **1** | **Souverainete & Licence** | Poids ouverts sous licence **Apache 2.0** (usage commercial et hebergement interne libres, zero fuite vers une API tierce). | Valide |
| **2** | **Specialisation Code & Tests** | Pre-entraine massivement sur du code (Python, SQL, JS/TS, Bash) + excellente generation de tests `pytest` et de JSON structure (`guided_json`). | Valide |
| **3** | **Capacite Multilingue & Extensibilite Darija** | Support natif solide en francais, anglais et arabe ; vocabulaire BPE (151 665) facilement extensible de **+399 fusions Darija** -> `152 064` sans oublier le FR/EN/Code. | Valide |
| **4** | **Dimensionnement VRAM GPU L4 (24 Go)** | En FP16 (~15,2 Go), il reste peu de place pour le Cache KV. Avec une **quantification manuelle GPTQ INT4** (`group_size=128`), les 28 couches lineaires passent a ~3,4 Go tandis que `embed_tokens` ($E$) et `lm_head` ($U$) restent en FP16 (~2,1 Go) pour proteger les +399 tokens darija. **Total poids : ~5,5 Go.** | Valide |
| **5** | **Budget Cache KV & GQA (Fenetre 8 192 tokens)** | Architecture **GQA** (28 couches, 4 tetes KV, dim 128, FP16) = **57,3 Ko/token**. Sur L4 (`--gpu-memory-utilization 0.9` -> ~21,7 Go utilisables), apres poids (5,5 Go) et activations (~1,1 Go), il reste **~15,1 Go de Cache KV** = **~263 000 tokens** (~16 450 blocs PagedAttention de 16 tokens). | Valide |
| **6** | **Capacite Concurrente & Serving vLLM** | Compatible nativement avec **vLLM** (`PagedAttention`, `Continuous Batching`, `--quantization gptq`, `--enable-lora` pour `lora_iliacode/` ~10 Mo en FP16). Avec `--max-num-seqs 32`, le serveur absorbe ~23 requetes simultanees + 9 resumes memoire asynchrones (~30 tok/s). | Valide |
| **7** | **Maitrise Scientifique (GPTQ Manuel)** | Calibration GPTQ controlee sur nos propres textes generiques (Python + FR + EN + Darija, nettoyes via `hygiene.py`), avec mesure directe de la perplexite FP16 vs GPTQ INT4 (`compare_perplexity.py`). | Valide |

## Conclusion
`Qwen2.5-Coder-7B-Instruct` adapte en **`moteur_darija/`** (Brique 1), compresse manuellement en **`moteur_darija_gptq/`** (INT4 GPTQ, $E/U$ en FP16) et servi par **vLLM** avec l'adaptateur separe **`lora_iliacode/`** repond a 100 % aux exigences de souverainete, latence, memoire L4 et qualite multilingue d'ILIACode.
