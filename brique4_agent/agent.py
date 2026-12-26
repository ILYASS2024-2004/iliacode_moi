"""Brique 4 - Boucle Agent ReAct (max 5 tours, 6 outils securises, arret honnete, streaming temps reel)."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from typing import Any

from brique2_serving.client_vllm import demander, obtenir_modele_base
from brique4_agent.assembleur import assembler_fenetre
from brique4_agent.outils import executer_outil
from brique4_agent.prompt_systeme import construire_prompt_systeme
from brique4_agent.schemas_json import (
    OUTILS_AUTORISES,
    SCHEMA_ETAPE_AGENT,
    SCHEMA_OUTIL_SEUL,
    SCHEMA_REPONSE_FINALE,
    valider_decision_agent,
)
from shared.config import DEPOT_DIR, MAX_MODEL_LEN

MAX_TOURS_DEFAUT = 5
SEUIL_CHROMA_FORT = 0.72
SEUIL_BM25_PERTINENCE = 3.5

_INDICES_DEPOT_RE = re.compile(
    r"(?i)(tickets/|facturation/|tests/|docs/|deploiement/|test_|clotur|valid|factur|"
    r"tck-\d+|sla|remboursement|bareme|acces_prod|conventions|pytest|depot|dépôt|repo|bug|"
    r"tva|ttc|avoir|relance|prorata|filiale|priorite|doublon|escalad|blue/green|rollback|"
    r"lister|fichiers?\s+du\s+d[eé]p[oô]t|dossier\s+)"
)

# Requetes qui exigent obligatoirement l'appel d'un vrai outil au Tour 1 (XGrammar SCHEMA_OUTIL_SEUL)
_ACTION_OUTIL_OBLIGATOIRE_RE = re.compile(
    r"(?i)("
    r"\b(?:lancer?|executer?|ex[eé]cuter?|run|fait|fais|lancez)\s+(?:les?\s+)?(?:tests?|pytest)|"
    r"\bpytest\b|"
    r"\b(?:lister?|affiche|montre|quels?)\s+(?:les?\s+)?fichiers?\b|"
    r"\b(?:lis|lire|ouvre|ouvrir)\s+(?:le\s+fichier\s+)?[\w./-]+\.(?:py|md|json)|"
    r"\b(?:cherche|chercher|recherche|rechercher)\s+dans\s+le\s+d[eé]p[oô]t|"
    r"\banalyse[r]?\s+le\s+(?:code|fichier)\s+[\w./-]+\.py"
    r")"
)

# Affirmation de resultat de test sans appel a lancer_tests (interdit par OWASP LLM07 / GenAI S7-8 p.25)
_AFFIRMATION_TEST_NON_VERIFIEE_RE = re.compile(
    r"(?i)(tests?\s+(?:ont\s+[eé]t[eé]\s+lanc[eé]s?|passent|r[eé]ussissent|[eé]chouent|sont\s+verts)|"
    r"tous\s+les\s+tests\s+passent|lanc[eé]s?\s+avec\s+succ[eè]s)"
)

_ARABE_RE = re.compile(r"[\u0600-\u06FF]")

_REFUS_APPEL_OUTIL_RE = re.compile(
    r"(?i)(je\s+ne\s+peux\s+pas\s+(?:rechercher|lire|lancer|acc[eé]der)|"
    r"vous\s+devriez\s+utiliser\s+l['’]?outil|"
    r"appelez\s+l['’]?outil|utilisez\s+(?:l['’]?outil\s+)?"
    + "|".join(OUTILS_AUTORISES)
    + r")"
)


def _filtrer_passages_pertinents(query: str, passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ne conserve les passages RAG que s'il y a un vrai lien lexical ou explicite avec le depot."""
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


def _resumer_observation(nom: str, obs: dict[str, Any]) -> str:
    """Resume lisible en 1 ligne pour l'affichage temps reel dans l'interface."""
    statut = obs.get("statut", "ok")
    if statut in {"refuse_securite", "erreur", "timeout"}:
        return str(obs.get("erreur") or obs.get("sortie") or statut)[:140]
    if nom == "lister_fichiers":
        return f"{len(obs.get('dossiers', []))} dossier(s), {len(obs.get('fichiers', []))} fichier(s)"
    if nom == "chercher_dans_depot":
        return f"{len(obs.get('passages', []))} passage(s) trouve(s)"
    if nom == "lire_fichier":
        return f"{obs.get('citation', obs.get('source', ''))}"
    if nom == "lancer_tests":
        return f"{obs.get('nb_passes', 0)} passes, {obs.get('nb_echecs', 0)} echecs"
    if nom == "analyser_code":
        return f"{obs.get('nb_fonctions', 0)} fonction(s), {len(obs.get('alertes_securite', []))} alerte(s)"
    if nom == "proposer_correction":
        return f"Diff unifie genere pour {obs.get('source', '')}"
    return str(statut)


def _fallback_react_local(
    query: str,
    role: str,
    passages: list[dict[str, Any]],
    outils_utilises: list[dict[str, Any]],
    on_event: Callable[[dict[str, Any]], None] | None,
) -> dict[str, Any]:
    """Repli local deterministe lorsque le serveur vLLM n'est pas encore demarre."""
    q_low = query.lower()
    diff_propose: str | None = None
    morceaux_reponse: list[str] = []

    # 0. Liste des fichiers si demande explicite
    if any(k in q_low for k in ("lister", "quels fichiers", "liste des fichiers", "structure du depot")):
        dossier = "tests" if "test" in q_low else ("tickets" if "ticket" in q_low else "")
        _emit(on_event, "tool_start", {"nom": "lister_fichiers", "args": {"chemin": dossier}})
        obs_ls = executer_outil("lister_fichiers", {"chemin": dossier}, role=role)
        outils_utilises.append({"nom": "lister_fichiers", "statut": obs_ls.get("statut", "ok"), "args": {"chemin": dossier}})
        _emit(on_event, "tool_end", {"nom": "lister_fichiers", "statut": obs_ls.get("statut"), "resume": _resumer_observation("lister_fichiers", obs_ls)})
        liste = obs_ls.get("dossiers", []) + obs_ls.get("fichiers", [])
        morceaux_reponse.append("### Contenu autorise du depot\n" + "\n".join(f"- `{x}`" for x in liste))

    # 1. Recherche RAG uniquement si la question concerne le depot
    if not passages and _INDICES_DEPOT_RE.search(query or ""):
        _emit(on_event, "tool_start", {"nom": "chercher_dans_depot", "args": {"requete": query, "top_k": 3}})
        obs_rag = executer_outil("chercher_dans_depot", {"requete": query, "top_k": 3}, role=role)
        outils_utilises.append({"nom": "chercher_dans_depot", "statut": obs_rag.get("statut", "ok"), "args": {"requete": query}})
        _emit(on_event, "tool_end", {"nom": "chercher_dans_depot", "statut": obs_rag.get("statut"), "resume": _resumer_observation("chercher_dans_depot", obs_rag)})
        passages = _filtrer_passages_pertinents(query, obs_rag.get("passages", []))
    sources = _extraire_citations_passages(passages)

    # 2. Si la question parle de tests ou d'echecs, execute reellement pytest
    if any(k in q_low for k in ("pytest", "test", "echou", "fail", "bug", "ti7", "validation", "cloture")):
        fichier_test = "tests/test_cloture.py" if "cloture" in q_low and "validation" not in q_low else "tests/test_validation.py"
        _emit(on_event, "tool_start", {"nom": "lancer_tests", "args": {"fichier_test": fichier_test}})
        obs = executer_outil("lancer_tests", {"fichier_test": fichier_test}, role=role)
        outils_utilises.append({"nom": "lancer_tests", "statut": obs.get("statut", "ok"), "args": {"fichier_test": fichier_test}})
        _emit(on_event, "tool_end", {"nom": "lancer_tests", "statut": obs.get("statut"), "resume": _resumer_observation("lancer_tests", obs)})
        morceaux_reponse.append(
            f"Execution de `{fichier_test}` : **{obs.get('nb_passes', 0)} passes**, **{obs.get('nb_echecs', 0)} echecs**."
        )
        if obs.get("nb_echecs", 0) > 0:
            echecs = re.findall(r"FAILED\s+([^\s]+)", obs.get("sortie", ""))
            if echecs:
                morceaux_reponse.append("Tests en echec detectes :\n" + "\n".join(f"- `{e}`" for e in echecs[:5]))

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
                outils_utilises.append({"nom": "proposer_correction", "statut": "ok", "args": {"chemin": "tickets/validation.py"}})

    if passages:
        top = passages[0]
        lang = "python" if top["source"].endswith(".py") else "markdown"
        extrait = "\n".join(top["texte"].splitlines()[:8])
        morceaux_reponse.append(
            f"### Passage pertinent (`{top['source']}:{top['lignes'][0]}-{top['lignes'][1]}`)\n"
            f"```{lang}\n{extrait}\n```"
        )
    elif not morceaux_reponse:
        morceaux_reponse.append("Je ne trouve pas cela dans le depot.")

    return {
        "reponse": "\n\n".join(morceaux_reponse),
        "sources": sources,
        "outils_utilises": outils_utilises,
        "diff_propose": diff_propose,
    }


def _choisir_modele_vllm(type_demande: str, query: str, forcer_base: bool = False) -> str | None:
    """Selectionne le moteur Darija complet (base) pour ReAct/explications/Darija arabe, ou LoRA iliacode pour code/tests."""
    if forcer_base or type_demande in {"explication", "agent_outil"} or _ARABE_RE.search(query or ""):
        return obtenir_modele_base()
    return None  # Utilise VLLM_MODEL_NAME (iliacode) par defaut


def _appeler_llm(
    fenetre: dict[str, Any],
    schema: dict[str, Any],
    type_demande: str,
    llm_fn: Callable[[list[dict[str, str]], dict[str, Any] | None], str] | None,
    modele: str | None = None,
) -> str:
    if llm_fn is not None:
        return llm_fn(fenetre["messages"], schema)
    return demander(
        messages=fenetre["messages"],
        type_demande=type_demande,
        schema_json=schema,
        modele=modele,
    )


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
    """Boucle ReAct (max 5 tours, 6 outils securises, decodage contraint XGrammar, arret honnete GenAI S6)."""
    system_prompt = construire_prompt_systeme()
    passages: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    outils_utilises: list[dict[str, Any]] = []
    sources_collectees: list[str] = []
    appels_deja_faits: set[str] = set()
    diff_propose: str | None = None
    auto_relance_outil_faite = False
    forcer_outil_prochain_tour = bool(_ACTION_OUTIL_OBLIGATOIRE_RE.search(query or ""))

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

        # Si une action outil est requise (et pas encore effectuee), XGrammar force SCHEMA_OUTIL_SEUL !
        schema_tour = SCHEMA_OUTIL_SEUL if (forcer_outil_prochain_tour and not outils_utilises) else SCHEMA_ETAPE_AGENT
        forcer_outil_prochain_tour = False
        modele_tour = None if llm_fn is not None else _choisir_modele_vllm(
            type_demande if tour == 1 else "agent_outil",
            query,
            forcer_base=(schema_tour is SCHEMA_OUTIL_SEUL or tour > 1),
        )

        try:
            brut = _appeler_llm(
                fenetre=fenetre,
                schema=schema_tour,
                type_demande=type_demande if tour == 1 else "agent_outil",
                llm_fn=llm_fn,
                modele=modele_tour,
            )
        except Exception as exc:
            _emit(on_event, "vllm_fallback", {"raison": str(exc)})
            return _fallback_react_local(query, role, passages, outils_utilises, on_event)

        try:
            decision = valider_decision_agent(brut)
        except ValueError as exc:
            observations.append({"nom": "validateur_json", "source": "validateur", "resultat": f"Format JSON invalide: {exc}"})
            continue

        if decision["type"] == "reponse":
            # Auto-correction (OWASP LLM07 / GenAI S6) : bloque l'hallucination d'un resultat de test ou le renvoi a l'utilisateur
            affirmation_test_sans_outil = bool(
                _AFFIRMATION_TEST_NON_VERIFIEE_RE.search(decision["texte"])
                and not any(o["nom"] == "lancer_tests" for o in outils_utilises)
            )
            if (
                not outils_utilises
                and not auto_relance_outil_faite
                and tour < max_tours
                and (_REFUS_APPEL_OUTIL_RE.search(decision["texte"]) or affirmation_test_sans_outil)
            ):
                auto_relance_outil_faite = True
                forcer_outil_prochain_tour = True
                observations.append(
                    {
                        "nom": "systeme_outil",
                        "source": "executeur",
                        "appel_json": brut if isinstance(brut, str) else json.dumps(brut, ensure_ascii=False),
                        "resultat": (
                            "Interdit d'annoncer un resultat de test ou de demander a l'utilisateur d'appeler un outil "
                            "sans l'avoir execute toi-meme. Appelle maintenant l'outil adapte (lancer_tests, lister_fichiers ou chercher_dans_depot)."
                        ),
                    }
                )
                continue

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

        # Appel d'un des 6 outils securises
        nom_outil = decision["nom"]
        args_outil = decision["args"]
        empreinte = f"{nom_outil}:{json.dumps(args_outil, sort_keys=True, ensure_ascii=False)}"
        if empreinte in appels_deja_faits:
            # Anti-boucle infinie : bascule directement vers l'arret honnete
            observations.append(
                {
                    "nom": "executeur",
                    "source": "executeur",
                    "resultat": f"L'outil {nom_outil} a deja ete appele avec ces memes arguments. Produis maintenant ta reponse finale.",
                }
            )
            break
        appels_deja_faits.add(empreinte)

        _emit(on_event, "tool_start", {"tour": tour, "nom": nom_outil, "args": args_outil})
        obs = executer_outil(nom_outil, args_outil, role=role)
        statut = str(obs.get("statut", "ok"))
        resume_obs = _resumer_observation(nom_outil, obs)
        outils_utilises.append({"nom": nom_outil, "statut": statut, "args": args_outil, "resume": resume_obs})
        _emit(on_event, "tool_end", {"tour": tour, "nom": nom_outil, "statut": statut, "resume": resume_obs})

        if obs.get("citation") and obs["citation"] not in sources_collectees:
            sources_collectees.append(obs["citation"])
        if nom_outil == "chercher_dans_depot" and isinstance(obs.get("passages"), list):
            passages = obs["passages"]
            for c in _extraire_citations_passages(obs["passages"]):
                if c not in sources_collectees:
                    sources_collectees.append(c)
        if nom_outil == "proposer_correction" and obs.get("diff"):
            diff_propose = obs["diff"]

        appel_str = json.dumps({"type": "outil", "nom": nom_outil, "args": args_outil}, ensure_ascii=False)
        observations.append(
            {
                "nom": nom_outil,
                "source": str(obs.get("citation") or obs.get("source") or nom_outil),
                "appel_json": appel_str,
                "resultat": json.dumps(obs, ensure_ascii=False),
            }
        )

    # Arret honnete (GenAI S6 p.25) : force un dernier appel avec SCHEMA_REPONSE_FINALE pour conclure proprement
    fenetre_fin = assembler_fenetre(
        system=system_prompt,
        resume_memoire=resume_memoire,
        passages=passages,
        historique=historique,
        question=query,
        observations=observations,
        max_tokens=MAX_MODEL_LEN,
    )
    try:
        brut_fin = _appeler_llm(
            fenetre=fenetre_fin,
            schema=SCHEMA_REPONSE_FINALE,
            type_demande=type_demande,
            llm_fn=llm_fn,
            modele=None if llm_fn is not None else obtenir_modele_base(),
        )
        dec_fin = valider_decision_agent(brut_fin)
        if dec_fin["type"] == "reponse" and dec_fin["texte"]:
            sources_finales = (
                _nettoyer_sources_reelles(list(dict.fromkeys(dec_fin["sources"] + sources_collectees)))
                if outils_utilises
                else []
            )
            _emit(on_event, "final_answer", {"tour": max_tours + 1, "sources": sources_finales})
            return {
                "reponse": dec_fin["texte"],
                "sources": sources_finales,
                "outils_utilises": outils_utilises,
                "diff_propose": diff_propose,
            }
    except Exception:
        pass

    return {
        "reponse": (
            "Je ne trouve pas cela dans le depot."
            if not outils_utilises
            else f"Synthese terminee apres {len(outils_utilises)} appel(s) d'outil."
        ),
        "sources": _nettoyer_sources_reelles(sources_collectees) if outils_utilises else [],
        "outils_utilises": outils_utilises,
        "diff_propose": diff_propose,
    }


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Pourquoi test_validation.py echoue ?"
    print(json.dumps(run_agent(q, role="dev"), ensure_ascii=False, indent=2))
