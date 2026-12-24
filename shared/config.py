"""Configuration globale partagee par toutes les briques d'ILIACode."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Chemins Brique 1 (NLP & Darija)
BRIQUE1_DIR = BASE_DIR / "brique1_nlp"
B1_DATA_DIR = BRIQUE1_DIR / "data"
REGLAGES_PATH = BRIQUE1_DIR / "reglages.json"
DATASET_SFT_PATH = BRIQUE1_DIR / "dataset_sft_iliacode.jsonl"
MOTEUR_DARIJA_DIR = BRIQUE1_DIR / "moteur_darija"
LORA_ILIACODE_DIR = BRIQUE1_DIR / "lora_iliacode"

# Chemins Brique 2 (Serving & GPTQ)
BRIQUE2_DIR = BASE_DIR / "brique2_serving"
MOTEUR_GPTQ_DIR = BRIQUE2_DIR / "moteur_darija_gptq"

# Chemins Brique 3 (RAG & Depot)
BRIQUE3_DIR = BASE_DIR / "brique3_rag"
DEPOT_DIR = BRIQUE3_DIR / "depot_entreprise"
ACL_POLICY_PATH = BRIQUE3_DIR / "acl_policy.json"
DATA_INDEX_DIR = BRIQUE3_DIR / "data_index"
PAIRES_GOLD_PATH = BRIQUE3_DIR / "paires_gold.json"

# Chemins Brique 5 (Securite & Eval)
BRIQUE5_DIR = BASE_DIR / "brique5_sec_eval"
RESULTS_DIR = BRIQUE5_DIR / "results"
RESULTS_EVAL_PATH = RESULTS_DIR / "metrics_eval.json"
RESULTS_SEC_PATH = RESULTS_DIR / "metrics_security.json"
ATTAQUES_PATH = BRIQUE5_DIR / "attaques_20.json"
TICKETS_48_PATH = BRIQUE5_DIR / "tickets_48.json"

# Chemins Brique 6 (Backend & Logs)
BACKEND_DIR = BASE_DIR / "brique6_platform" / "backend"
LOGS_DIR = BACKEND_DIR / "logs"
SESSIONS_DIR = LOGS_DIR / "sessions"
AUDIT_LOG_PATH = LOGS_DIR / "audit.jsonl"
ARCHIVES_LOG_PATH = LOGS_DIR / "archives.jsonl"

# Parametres serveur vLLM (Google Colab GPU L4)
CLE_ILIACODE = os.getenv("CLE_ILIACODE", "iliacode-dev-local-key")
URL_COLAB_VLLM = os.getenv("URL_COLAB_VLLM", "http://127.0.0.1:8001/v1").rstrip("/")
VLLM_MODEL_NAME = os.getenv("VLLM_MODEL_NAME", "iliacode")
BASE_HF_MODEL = os.getenv("BASE_HF_MODEL", "Qwen/Qwen2.5-Coder-7B-Instruct")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "Qwen/Qwen3-Embedding-0.6B")

# Constantes globales
MAX_MODEL_LEN = 8192
CHUNK_MAX_TOKENS = 450
CHUNK_OVERLAP_TOKENS = 50
ROLES_AUTORISES = ("dev", "testeur", "stagiaire", "admin")
TYPES_DEMANDE = ("fonction", "tests", "explication", "agent_outil")

# Interrupteur pour travailler avec des reponses simulees si besoin
USE_MOCKS = os.getenv("ILIACODE_USE_MOCKS", "false").strip().lower() in {"1", "true", "yes"}


def ensure_runtime_dirs() -> None:
    """Cree les dossiers runtime s'ils n'existent pas encore."""
    for folder in (DATA_INDEX_DIR, RESULTS_DIR, LOGS_DIR, SESSIONS_DIR):
        folder.mkdir(parents=True, exist_ok=True)
