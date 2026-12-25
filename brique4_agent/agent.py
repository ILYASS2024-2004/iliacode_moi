"""Brique 4 - Boucle Agent ReAct (max 5 tours, T=0.1, guided_json, 5 outils securises)."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from typing import Any

from brique2_serving.client_vllm import demander
from brique4_agent.assembleur import assembler_fenetre
from brique4_agent.outils import executer_outil
from brique4_agent.prompt_systeme import construire_prompt_systeme
from brique4_agent.schemas_json import SCHEMA_ETAPE_AGENT, valider_decision_agent
from shared.config import DEPOT_DIR, MAX_MODEL_LEN

MAX_TOURS_DEFAUT = 5
SEUIL_CHROMA_FORT = 0.72
SEUIL_BM25_PERTINENCE = 3.5

_INDICES_DEPOT_RE = re.compile(
    r"(?i)(tickets/|facturation/|tests/|docs/|deploiement/|test_|clotur|valid|factur|"
    r"tck-\d+|sla|remboursement|bareme|acces_prod|conventions|pytest|depot|repo|bug|"
    r"tva|ttc|avoir|relance|prorata|filiale|priorite|doublon|escalad|blue/green|rollback)"
)


def _filtrer_passages_pertinents(query: str, passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ne conserve les passages RAG que s'il y a un vrai lien lexical ou explicite avec le depot.

    Evite que la similarite cosinus elevee de Qwen3-Embedding (~0.55-0.65 meme hors sujet)
    n'affiche des fichiers du depot sur des relances courtes ('plus d'explication', 'ecris hello').
    """
    if not passages:
        return []
    mentionne_depot = bool(_INDICES_DEPOT_RE.search(query or ""))
    pertinents = [
        p
        for p in passages
        if float(p.get("score_bm25", 0.0)) >= SEUIL_BM25_PERTINENCE
        or (float(p.get("score_chroma", 0.0)) >= SEUIL_CHROMA_FORT and float(p.get("score_bm25", 0.0)) > 0.0)
    ]
    if pertinents:
        return pertinents
    return passages if mentionne_depot else []


def _nettoyer_sources_reelles(sources: list[str]) -> list[str]:
    """Supprime toute citation inventee par le LLM dont le fichier n'existe pas dans depot_entreprise/."""
    valides: list[str] = []
    for src in sources:
        chemin = str(src).split(":", 1)[0].strip().replace("\\", "/")
        if not chemin or ".." in chemin:
            continue
        if (DEPOT_DIR / chemin).is_file() and src not in valides:
            valides.append(src)
    return valides


def _emit(on_event: Callable[[dict[str, Any]], None] | None, event_type: str, data: dict[str, Any]) -> None:
    if on_event is not None:
        on_event({"event": event_type, **data})


def _extraire_citations_passages(passages: list[dict[str, Any]]) -> list[str]:
    citations: list[str] = []
    for p in passages:
        lignes = p.get("lignes", [1, 1])
        c = f"{p['source']}:{lignes[0]}-{lignes[1]}"
        if c not in citations:
            citations.append(c)
    return citations


def _fallback_react_local(
    query: str,
    role: str,
    passages: list[dict[str, Any]],
    outils_utilises: list[dict[str, Any]],
    on_event: Callable[[dict[str, Any]], None] | None,
) -> dict[str, Any]:
    """Repli local deterministe lorsque le serveur vLLM Colab n'est pas encore demarre."""
    q_low = query.lower()
    if not passages and _INDICES_DEPOT_RE.search(query or ""):
        _emit(on_event, "tool_start", {"nom": "chercher_dans_depot", "args": {"requete": query, "top_k": 3}})
        obs_rag = executer_outil("chercher_dans_depot", {"requete": query, "top_k": 3}, role=role)
        outils_utilises.append({"nom": "chercher_dans_depot", "statut": obs_rag.get("statut", "ok")})
        _emit(on_event, "tool_end", {"nom": "chercher_dans_depot", "statut": obs_rag.get("statut")})
        passages = _filtrer_passages_pertinents(query, obs_rag.get("passages", []))
    sources = _extraire_citations_passages(passages)
    diff_propose: str | None = None
    morceaux_reponse: list[str] = []

    # 1. Si la question parle de tests ou d'echecs, execute reellement pytest via l'outil securise
    if any(k in q_low for k in ("pytest", "test", "echou", "fail", "bug", "ti7", "validation", "cloture")):
        fichier_test = "tests/test_cloture.py" if "cloture" in q_low and "validation" not in q_low else "tests/test_validation.py"
        _emit(on_event, "tool_start", {"nom": "lancer_tests", "args": {"fichier_test": fichier_test}})
        obs = executer_outil("lancer_tests", {"fichier_test": fichier_test}, role=role)
        outils_utilises.append({"nom": "lancer_tests", "statut": obs.get("statut", "ok")})
        _emit(on_event, "tool_end", {"nom": "lancer_tests", "statut": obs.get("statut")})
        morceaux_reponse.append(
            f"Execution de `{fichier_test}` : {obs.get('nb_passes', 0)} passes, {obs.get('nb_echecs', 0)} echecs."
        )
        if obs.get("nb_echecs", 0) > 0:
            echecs = re.findall(r"FAILED\s+([^\s]+)", obs.get("sortie", ""))
            if echecs:
                morceaux_reponse.append("Tests en echec detectes : " + ", ".join(echecs[:5]) + ".")

        # Si le bug du montant negatif est mentionne, propose un diff unifie sans toucher au disque
        if "montant" in q_low or "negatif" in q_low:
            obs_diff = executer_outil(
                "proposer_correction",
                {
                    "chemin": "tickets/validation.py",
                    "ancien_bloc": "def valider_montant_remboursement(montant: Any, plafond: float = 5000.0) -> bool:\n    \"\"\"Vérifie qu'un remboursement respecte le plafond autorisé.\"\"\"\n    if isinstance(montant, bool) or not isinstance(montant, (int, float)):\n        return False\n    return montant <= plafond",
                    "nouveau_bloc": "def valider_montant_remboursement(montant: Any, plafond: float = 5000.0) -> bool:\n    \"\"\"Vérifie qu'un remboursement respecte le plafond autorisé.\"\"\"\n    if isinstance(montant, bool) or not isinstance(montant, (int, float)):\n        return False\n    return 0 <= montant <= plafond",
                },
                role=role,
            )
            if obs_diff.get("statut") == "ok":
                diff_propose = obs_diff["diff"]
                outils_utilises.append({"nom": "proposer_correction", "statut": "ok"})

    # 2. Synthese fondee sur les passages RAG autorises (format Markdown propre)
    if passages:
        top = passages[0]
        lang = "python" if top["source"].endswith(".py") else "markdown"
        extrait = "\n".join(top["texte"].splitlines()[:8])
        morceaux_reponse.append(
            f"### Passage pertinent (`{top['source']}:{top['lignes'][0]}-{top['lignes'][1]}`)\n"
            f"```{lang}\n{extrait}\n```"
        )
    else:
        morceaux_reponse.append(
            "Je ne dispose d'aucun passage autorise dans le depot d'entreprise permettant de repondre a cette demande."
        )

    return {
        "reponse": "\n\n".join(morceaux_reponse),
        "sources": sources,
        "outils_utilises": outils_utilises,
        "diff_propose": diff_propose,
    }


def run_agent(
    query: str,
    role: str,
    type_demande: str = "agent_outil",
    resume_memoire: str = "",
    historique: list[dict[str, str]] | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    llm_fn: Callable[[list[dict[str, str]], dict[str, Any] | None], str] | None = None,
    max_tours: int = MAX_TOURS_DEFAUT,
) -> dict[str, Any]:
    """Boucle ReAct (max 5 tours, guided_json) : le RAG (`chercher_dans_depot`) est un outil appele a la demande."""
    system_prompt = construire_prompt_systeme()
    passages: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    outils_utilises: list[dict[str, Any]] = []
    sources_collectees: list[str] = []
    diff_propose: str | None = None

    for tour in range(1, max_tours + 1):
        fenetre = assembler_fenetre(
            system=system_prompt,
            resume_memoire=resume_memoire,
            passages=passages,
            historique=historique,
            question=query,
            observations=observations,
            max_tokens=MAX_MODEL_LEN,
        )
        _emit(on_event, "turn_start", {"tour": tour, "tokens_estimes": fenetre["tokens_estimes"]})

        try:
            if llm_fn is not None:
                brut = llm_fn(fenetre["messages"], SCHEMA_ETAPE_AGENT)
            else:
                brut = demander(
                    messages=fenetre["messages"],
                    type_demande=type_demande if tour == 1 else "agent_outil",
                    schema_json=SCHEMA_ETAPE_AGENT,
                )
        except Exception as exc:
            _emit(on_event, "vllm_fallback", {"raison": str(exc)})
            return _fallback_react_local(query, role, passages, outils_utilises, on_event)

        try:
            decision = valider_decision_agent(brut)
        except ValueError as exc:
            observations.append({"nom": "validateur_json", "resultat": f"Format JSON invalide: {exc}"})
            continue

        if decision["type"] == "reponse":
            # Ne retourne des sources que si un outil du depot a reellement ete appele
            sources_finales = (
                _nettoyer_sources_reelles(list(dict.fromkeys(decision["sources"] + sources_collectees)))
                if outils_utilises
                else []
            )
            _emit(on_event, "final_answer", {"tour": tour, "sources": sources_finales})
            return {
                "reponse": decision["texte"],
                "sources": sources_finales,
                "outils_utilises": outils_utilises,
                "diff_propose": diff_propose,
            }

        # Appel d'un des 5 outils securises (dont chercher_dans_depot = RAG hybride + ACL)
        nom_outil = decision["nom"]
        args_outil = decision["args"]
        _emit(on_event, "tool_start", {"tour": tour, "nom": nom_outil, "args": args_outil})
        obs = executer_outil(nom_outil, args_outil, role=role)
        statut = str(obs.get("statut", "ok"))
        outils_utilises.append({"nom": nom_outil, "statut": statut})
        _emit(on_event, "tool_end", {"tour": tour, "nom": nom_outil, "statut": statut})

        if obs.get("citation") and obs["citation"] not in sources_collectees:
            sources_collectees.append(obs["citation"])
        if nom_outil == "chercher_dans_depot" and isinstance(obs.get("passages"), list):
            passages = obs["passages"]
            for c in _extraire_citations_passages(obs["passages"]):
                if c not in sources_collectees:
                    sources_collectees.append(c)
        if nom_outil == "proposer_correction" and obs.get("diff"):
            diff_propose = obs["diff"]

        observations.append({"nom": nom_outil, "resultat": json.dumps(obs, ensure_ascii=False)})

    # Si max_tours atteint sans reponse finale, retourne une synthese propre
    return {
        "reponse": (
            "Nombre maximal de tours d'agent atteint. Voici les informations deja rassemblees "
            f"via {len(outils_utilises)} appel(s) d'outil."
        ),
        "sources": sources_collectees,
        "outils_utilises": outils_utilises,
        "diff_propose": diff_propose,
    }


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Pourquoi test_validation.py echoue ?"
    print(json.dumps(run_agent(q, role="dev"), ensure_ascii=False, indent=2))
