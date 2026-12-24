"""Brique 4 - Assembleur de fenetre sous budget strict 8 192 tokens (Cache KV friendly)."""

from __future__ import annotations

from typing import Any

from brique3_rag.chunker import compter_tokens
from shared.config import MAX_MODEL_LEN

MAX_RESUME_TOKENS = 250
RESERVE_REPONSE_TOKENS = 640


def _tronquer_tokens(texte: str, max_tokens: int) -> str:
    """Tronque proprement un texte pour rester sous max_tokens."""
    if not texte or compter_tokens(texte) <= max_tokens:
        return texte
    mots = texte.split()
    sortie: list[str] = []
    for mot in mots:
        candidat = " ".join(sortie + [mot])
        if compter_tokens(candidat) > max_tokens:
            break
        sortie.append(mot)
    return " ".join(sortie) + " ..."


def assembler_fenetre(
    system: str,
    resume_memoire: str = "",
    passages: list[dict[str, Any]] | None = None,
    historique: list[dict[str, str]] | None = None,
    question: str = "",
    observations: list[dict[str, Any]] | None = None,
    max_tokens: int = MAX_MODEL_LEN,
) -> dict[str, Any]:
    """Assemble le contexte dans l'ordre optimal pour le Cache KV vLLM sous budget strict.

    Ordre strict :
    1. System Prompt fixe (jamais modifie pour preserver le prefixe KV)
    2. Bloc [RESUME DE LA CONVERSATION] (~200-250 tokens)
    3. Passages RAG autorises (ChromaDB + BM25 + ACL)
    4. 2 derniers echanges bruts (max 4 messages) + Question courante + Observations d'outils
    """
    budget_entree = max(512, max_tokens - RESERVE_REPONSE_TOKENS)
    messages: list[dict[str, str]] = [{"role": "system", "content": system}]
    tokens_utilises = compter_tokens(system)

    # 2. Bloc [RESUME DE LA CONVERSATION]
    resume_clean = (resume_memoire or "").strip()
    if resume_clean:
        resume_borne = _tronquer_tokens(resume_clean, MAX_RESUME_TOKENS)
        bloc_resume = f"[RESUME DE LA CONVERSATION]\n{resume_borne}"
        t_res = compter_tokens(bloc_resume)
        if tokens_utilises + t_res <= budget_entree:
            messages.append({"role": "user", "content": bloc_resume})
            tokens_utilises += t_res

    # Reserve minimale pour la question courante + observations recentes
    q_msg = {"role": "user", "content": question.strip()}
    t_question = compter_tokens(q_msg["content"])

    obs_msgs: list[dict[str, str]] = []
    t_obs = 0
    for obs in (observations or [])[-5:]:
        txt_obs = f"[OBSERVATION OUTIL {obs.get('nom', 'outil')}]\n{str(obs.get('resultat', ''))[:1600]}"
        t_obs += compter_tokens(txt_obs)
        obs_msgs.append({"role": "user", "content": txt_obs})

    # 2 derniers echanges bruts (au plus 4 messages : user/assistant x2)
    hist_msgs: list[dict[str, str]] = []
    t_hist = 0
    for msg in (historique or [])[-4:]:
        role = msg.get("role", "user")
        if role not in {"user", "assistant"}:
            continue
        contenu = _tronquer_tokens(str(msg.get("content", "")), 220)
        t_hist += compter_tokens(contenu)
        hist_msgs.append({"role": role, "content": contenu})

    budget_rag = max(0, budget_entree - tokens_utilises - t_question - t_obs - t_hist)

    # 3. Passages RAG autorises (tronques ou filtres si le budget est atteint)
    passages_formates: list[str] = []
    rag_tokens = 0
    for idx, p in enumerate(passages or [], start=1):
        lignes = p.get("lignes", [1, 1])
        citation = f"{p.get('source', 'inconnu')}:{lignes[0]}-{lignes[1]}"
        bloc = f"[P{idx} | {citation}]\n{p.get('texte', '')}"
        bt = compter_tokens(bloc)
        if rag_tokens + bt <= budget_rag:
            passages_formates.append(bloc)
            rag_tokens += bt
        elif budget_rag - rag_tokens >= 80:
            passages_formates.append(_tronquer_tokens(bloc, budget_rag - rag_tokens))
            rag_tokens = budget_rag
            break
        else:
            break

    if passages_formates:
        bloc_rag = "[PASSAGES RAG AUTORISES]\n" + "\n\n".join(passages_formates)
        messages.append({"role": "user", "content": bloc_rag})
        tokens_utilises += compter_tokens(bloc_rag)

    # 4. Historique recent + Question courante + Observations d'outils
    messages.extend(hist_msgs)
    messages.append(q_msg)
    messages.extend(obs_msgs)

    total_estime = sum(compter_tokens(m["content"]) for m in messages)
    # Garde-fou final strict <= max_tokens
    while total_estime > max_tokens and len(messages) > 2:
        # Retire le message d'historique/RAG le plus ancien (jamais system ni la question)
        messages.pop(1)
        total_estime = sum(compter_tokens(m["content"]) for m in messages)

    return {
        "messages": messages,
        "tokens_estimes": total_estime,
        "budget_max": max_tokens,
        "passages_inclus": len(passages_formates),
    }
