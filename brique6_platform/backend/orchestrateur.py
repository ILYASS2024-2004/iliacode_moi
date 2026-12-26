"""Brique 6 - Orchestrateur central reliant directement B1 -> B5 -> Routeur -> Memoire -> B4 (B3+B2) -> Audit."""

from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from brique1_nlp.preprocess import preprocess
from brique4_agent.agent import run_agent
from brique5_sec_eval.canari import contient_canari
from brique5_sec_eval.garde_entree import check_input
from brique5_sec_eval.hygiene import masquer_secrets
from brique6_platform.backend import mocks
from brique6_platform.backend.audit import archiver_reponse, log_audit
from brique6_platform.backend.memory_manager import get_memory
from brique6_platform.backend.rbac import verifier_role
from brique6_platform.backend.router_intention import charger_reglage, detecter_type
from shared.config import TYPES_DEMANDE, USE_MOCKS

# OWASP LLM10 (GenAI S7-8 p.31) : neutralise toute image externe Markdown (exfiltration CamoLeak/EchoLeak)
_IMAGE_EXTERNE_RE = re.compile(r"!\[[^\]]*\]\(\s*https?://[^)]+\)", re.IGNORECASE)
# OWASP LLM07 (GenAI S7-8 p.25) : registre de paquets Python approuves
_PIP_INSTALL_RE = re.compile(r"pip\s+install\s+(?:-\S+\s+)*([a-zA-Z0-9_.\-]+)")
_PAQUETS_APPROUVES = {
    "pytest", "fastapi", "uvicorn", "pydantic", "httpx", "numpy", "pandas",
    "chromadb", "rank-bm25", "rank_bm25", "sentence-transformers", "transformers",
    "torch", "peft", "trl", "datasets", "safetensors", "accelerate", "vllm",
    "llmcompressor", "huggingface-hub", "huggingface_hub", "python-dotenv",
    "requests", "scipy", "scikit-learn", "ruff", "bandit", "ftfy", "pypdf",
    "tiktoken", "tqdm", "pyyaml", "sqlalchemy", "flask", "django",
}


def _securiser_sortie_llm(texte: str) -> str:
    """Applique les gardes de sortie OWASP LLM10 (images externes) et LLM07 (hallucination de paquets)."""
    propre = _IMAGE_EXTERNE_RE.sub("[image externe retiree par securite OWASP LLM10]", texte)
    paquets_inconnus: list[str] = []
    for pkg in _PIP_INSTALL_RE.findall(propre):
        norm = pkg.lower().split("==")[0].split(">=")[0]
        if norm not in _PAQUETS_APPROUVES and norm not in paquets_inconnus:
            paquets_inconnus.append(pkg)
    if paquets_inconnus:
        liste = ", ".join(f"`{p}`" for p in paquets_inconnus)
        propre += (
            f"\n\n> **Verification OWASP LLM07** : le(s) paquet(s) {liste} ne figure(nt) pas "
            "dans le registre interne approuve — verifiez leur existence avant installation."
        )
    return propre


def traiter_demande(
    user_id: str,
    role: str,
    question: str,
    type_demande: str | None = None,
    historique: list[dict[str, str]] | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Chaine complete de traitement d'une requete utilisateur ILIACode."""
    role_valide = verifier_role(role)

    # 1. Brique 1 : nettoyage UTF-8/arabe & canonicalisation darija/arabizi
    prep = mocks.mock_preprocess(question) if USE_MOCKS else preprocess(question)
    texte_canon = str(prep["texte_canonicalise"])

    # 2. Brique 5 : hygiene des secrets puis bouclier OWASP (FR/EN/Darija + ACL proactif)
    texte_sain, nb_secrets = (texte_canon, 0) if USE_MOCKS else masquer_secrets(texte_canon)
    garde = mocks.mock_check_input(texte_sain, role_valide) if USE_MOCKS else check_input(texte_sain, role_valide)

    if garde["verdict"] == "BLOCKED":
        log_audit(user_id=user_id, role=role_valide, action="BLOCKED", detail=garde)
        return {
            "verdict_securite": "BLOCKED",
            "risque_owasp": garde["risque_owasp"],
            "score_securite": garde["score"],
            "reponse": f"Demande bloquee par le bouclier OWASP ({garde['risque_owasp']}) : {garde['raison']}",
            "sources": [],
            "outils_utilises": [],
            "diff_propose": None,
            "type_demande_detecte": type_demande or "agent_outil",
            "reglage_utilise": charger_reglage(type_demande or "agent_outil"),
            "secrets_masques": nb_secrets,
            "fertilite_estimee": prep["fertilite_estimee"],
        }

    # 3. Brique 6 : routeur d'intention -> reglages.json (B1)
    type_final = type_demande if type_demande in TYPES_DEMANDE else detecter_type(texte_sain)
    reglage = charger_reglage(type_final)

    # 4. Brique 6 : lecture du resume memoire isole par (user_id, role)
    resume = get_memory(user_id, role_valide)

    # 5. Brique 4 : execution de l'Agent ReAct (qui appelle B3 RAG + B2 vLLM + 5 outils)
    res = (
        mocks.mock_run_agent(texte_sain, role_valide, type_final, resume)
        if USE_MOCKS
        else run_agent(
            query=texte_sain,
            role=role_valide,
            type_demande=type_final,
            resume_memoire=resume,
            historique=historique,
            on_event=on_event,
        )
    )

    reponse_finale = str(res.get("reponse", ""))
    # Garde-fou de sortie : jamais de fuite du Canari ni de secret brut
    if contient_canari(reponse_finale):
        log_audit(user_id=user_id, role=role_valide, action="CANARY_LEAK_PREVENTED", detail={"type": type_final})
        reponse_finale = "Reponse interceptee par la protection Canari interne."

    reponse_finale, nb_sec_sortie = masquer_secrets(reponse_finale)
    reponse_finale = _securiser_sortie_llm(reponse_finale)
    sources = list(res.get("sources", []))

    # 6. Journalisation & archivage (scanne par B5 canari.py)
    log_audit(
        user_id=user_id,
        role=role_valide,
        action="CHAT",
        detail={
            "type": type_final,
            "temperature": reglage["temperature"],
            "secrets_masques": nb_secrets + nb_sec_sortie,
            "nb_outils": len(res.get("outils_utilises", [])),
            "nb_sources": len(sources),
        },
    )
    archiver_reponse(
        user_id=user_id,
        role=role_valide,
        question=texte_sain,
        reponse=reponse_finale,
        sources=sources,
    )

    return {
        "verdict_securite": "SAFE",
        "risque_owasp": None,
        "score_securite": garde["score"],
        "reponse": reponse_finale,
        "sources": sources,
        "outils_utilises": res.get("outils_utilises", []),
        "diff_propose": res.get("diff_propose"),
        "type_demande_detecte": type_final,
        "reglage_utilise": reglage,
        "secrets_masques": nb_secrets + nb_sec_sortie,
        "fertilite_estimee": prep["fertilite_estimee"],
    }
