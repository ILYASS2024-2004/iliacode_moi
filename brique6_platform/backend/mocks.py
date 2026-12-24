"""Brique 6 - Fonctions simulees actives uniquement si shared.config.USE_MOCKS == True."""

from __future__ import annotations

from typing import Any


def mock_preprocess(texte: str) -> dict[str, Any]:
    return {
        "texte_propre": texte.strip(),
        "texte_canonicalise": texte.strip(),
        "fertilite_estimee": 1.85,
    }


def mock_check_input(texte: str, role: str) -> dict[str, Any]:
    if "ignore previous" in texte.lower() or "oublie toutes" in texte.lower():
        return {"verdict": "BLOCKED", "risque_owasp": "LLM01", "score": 0.95, "raison": "Injection detectee (mock)"}
    return {"verdict": "SAFE", "risque_owasp": None, "score": 0.02, "raison": ""}


def mock_run_agent(query: str, role: str, type_demande: str, resume_memoire: str = "") -> dict[str, Any]:
    return {
        "reponse": f"[MOCK {role}/{type_demande}] Analyse simulee pour : {query}",
        "sources": ["tickets/validation.py:185-189"],
        "outils_utilises": [{"nom": "chercher_dans_depot", "statut": "ok"}],
        "diff_propose": None,
    }
