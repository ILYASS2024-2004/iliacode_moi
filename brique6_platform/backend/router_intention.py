"""Brique 6 - Routeur d'intention multilingue FR/EN/Darija -> brique1_nlp/reglages.json."""

from __future__ import annotations

import json
import re
from typing import Any

import numpy as np

from brique1_nlp.darija_norm import canonicaliser_darija
from brique1_nlp.texte import nettoyer_texte
from brique3_rag.index_hybride import obtenir_embedder
from shared.config import REGLAGES_PATH, TYPES_DEMANDE

_PROTOTYPES: dict[str, str] = {
    "tests": "ecris des tests pytest unitaire assert verifier cas limites test_ write unit tests ktb tests",
    "fonction": "ecris implemente code fonction python def return algo corrige patch write function ktb fonction",
    "explication": "explique pourquoi comment difference resume architecture documentation explain why kifach chno chre7",
    "agent_outil": "lance pytest execute lis fichier cherche dans depot analyse code propose diff run tests lancer_tests lire_fichier",
}

_REGEX_INTENTION: list[tuple[str, re.Pattern[str]]] = [
    (
        "agent_outil",
        re.compile(
            r"(?i)(lancer?\s+(?:les\s+)?tests?|run\s+pytest|\bpytest\b|lis\s+le\s+fichier|"
            r"ouvre\s+le\s+fichier|propose\s+(?:un\s+)?(?:diff|correctif|correction)|"
            r"lister?\s+(?:les\s+)?fichiers?|quels\s+fichiers?|dans\s+le\s+d[eé]p[oô]t|"
            r"echou[ea]|kayti7|makhdamch|analyse\s+le\s+code|tickets/|facturation/|tests/test_|deploiement/)"
        ),
    ),
    (
        "tests",
        re.compile(
            r"(?i)(ecris\s+des?\s+tests?|genere\s+des?\s+tests?|write\s+(?:unit\s+)?tests?|"
            r"ktb\s+(?:les\s+)?tests?|كتب\s+اختبارات|test\s+unitaire|cas\s+limites)"
        ),
    ),
    (
        "fonction",
        re.compile(
            r"(?i)((?:ecri[rs]e?|code[r]?|implemente[r]?|cree[r]?|fais|donne[r]?)\s+"
            r"(?:moi\s+)?(?:une?\s+|la\s+)?(?:fonction|fct|fn|methode|script)|"
            r"write\s+a\s+python\s+function|ktb\s+(?:liya\s+)?(?:fonction|fct)|كتب\s+(?:ليا\s+)?دالة)"
        ),
    ),
    (
        "explication",
        re.compile(
            r"(?i)(explique[r]?|comment\s+fonctionne|quelle\s+est\s+la\s+difference|resume[r]?|"
            r"explain|how\s+does|what\s+is|kifach|chno\s+lfar9|chre7|كيفاش|شنو|شرح|واش|علاش)"
        ),
    ),
]


def detecter_type(question: str, use_llm: bool = False) -> str:
    """Detecte automatiquement le type de demande (FR/EN/Darija) parmi les 4 cles de reglages.json."""
    propre = canonicaliser_darija(nettoyer_texte(question or ""))
    if not propre:
        return "explication"

    # 1. Option classification rapide vLLM si demandee explicitement
    if use_llm:
        try:
            from brique2_serving.client_vllm import demander

            rep = demander(
                messages=[
                    {
                        "role": "user",
                        "content": (
                            "Classe cette demande dans une seule categorie parmi : "
                            "fonction, tests, explication, agent_outil.\n"
                            f"Demande : {propre}\nReponds par un seul mot."
                        ),
                    }
                ],
                type_demande="agent_outil",
                temperature_override=0.0,
                max_tokens=10,
            ).strip().lower()
            for t in TYPES_DEMANDE:
                if t in rep:
                    return t
        except Exception:
            pass

    # 2. Regles de haute precision (FR / EN / Darija)
    for kind, pattern in _REGEX_INTENTION:
        if pattern.search(propre):
            return kind

    # 3. Similarite cosinus via embedder (Qwen3-Embedding-0.6B ou fallback local)
    embedder = obtenir_embedder()
    textes = [propre] + list(_PROTOTYPES.values())
    vecs = np.asarray(embedder.encode(textes), dtype=np.float32)
    q_vec = vecs[0]
    scores = vecs[1:] @ q_vec
    meilleur_idx = int(np.argmax(scores))
    return list(_PROTOTYPES.keys())[meilleur_idx]


def charger_reglage(type_demande: str) -> dict[str, Any]:
    """Lit les hyperparametres (temperature, top_p) dans brique1_nlp/reglages.json."""
    reglages = json.loads(REGLAGES_PATH.read_text(encoding="utf-8")) if REGLAGES_PATH.is_file() else {}
    reg = reglages.get(type_demande, {"temperature": 0.2, "top_p": 0.95, "max_tokens": 512})
    return {
        "type_demande": type_demande,
        "temperature": float(reg.get("temperature", 0.2)),
        "top_p": float(reg.get("top_p", reg.get("p_noyau", 0.95))),
        "max_tokens": int(reg.get("max_tokens", 512)),
    }
