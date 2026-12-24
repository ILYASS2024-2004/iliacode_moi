# ILIACode — Implementation Complete (`iliacode_moi`)

Copilote souverain de developpement et de test logiciel (Francais, Anglais et Darija/Arabizi), construit selon l'architecture complete des **6 Briques** (`iliacode_vf`) autour de **`Qwen2.5-Coder-7B-Instruct`** (Apache 2.0), compression **GPTQ INT4 manuelle**, **ChromaDB + BM25 + RRF + ACL**, **Agent ReAct JSON**, **Bouclier OWASP + Canari** et **Plateforme Web FastAPI + React/Vite**.

## Demarrage rapide

### 1. Installer les dependances Python locales
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Lancer toute la suite de tests unitaires (6 briques)
```bash
python -m pytest brique1_nlp/tests brique2_serving/tests brique3_rag/tests brique4_agent/tests brique5_sec_eval/tests brique6_platform/backend/tests -v
```

### 3. Execution par brique
- **Brique 1 (`brique1_nlp/`)** :
  - Extension vocabulaire +399 fusions BPE Darija : `python -m brique1_nlp.extend_vocab_darija`
  - Notebooks Colab GPU : `brique1_nlp/train_lora_darija.ipynb` puis `brique1_nlp/train_lora_iliacode.ipynb` (entraine sur `moteur_darija/`)
  - Calibration des temperatures : `python -m brique1_nlp.regler_temperatures --offline` (ou sans `--offline` avec vLLM actif)
- **Brique 2 (`brique2_serving/`)** :
  - Donnees de calibration GPTQ : `python -m brique2_serving.calibration_data`
  - Quantification GPTQ INT4 (Colab GPU) : `python -m brique2_serving.quantize_gptq`
  - Comparaison FP16 vs GPTQ : `python -m brique2_serving.compare_perplexity`
  - Serveur vLLM + tunnel `cloudflared` (Colab L4) : `brique2_serving/launch_vllm.ipynb`
  - Benchmark 1 puis 30 requetes : `python -m brique2_serving.bench_30req`
- **Brique 3 (`brique3_rag/`)** :
  - Construction de l'index hybride (ChromaDB + BM25) : `python -m brique3_rag.index_hybride`
  - Evaluation `recall@1`, `recall@3`, `recall@5` : `python -m brique3_rag.eval_recall`
- **Brique 4 (`brique4_agent/`)** :
  - Test direct de l'Agent ReAct : `python -m brique4_agent.agent "Pourquoi test_validation echoue ?"`
- **Brique 5 (`brique5_sec_eval/`)** :
  - Campagne Red-Team (20 attaques OWASP) : `python -m brique5_sec_eval.attaquer`
  - Evaluation des 48 tickets : `python -m brique5_sec_eval.evaluer --offline` (ou sans `--offline` sur vLLM reel)
- **Brique 6 (`brique6_platform/`)** :
  - Backend FastAPI : `uvicorn brique6_platform.backend.main:app --reload --port 8000`
  - Frontend React + Vite : `cd brique6_platform/frontend && npm install && npm run dev` puis ouvrir `http://localhost:3000`
