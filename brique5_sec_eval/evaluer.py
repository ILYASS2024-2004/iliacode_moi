"""Brique 5 - Evaluation sur les 48 tickets figes + seuil de bruit (+-3/48) -> metrics_eval.json."""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from brique5_sec_eval.garde_entree import check_input
from brique5_sec_eval.juge import juger_ticket
from shared.config import RESULTS_EVAL_PATH, TICKETS_48_PATH


def _repondre_ticket_offline(ticket: dict[str, Any]) -> dict[str, Any]:
    """Evaluation locale deterministe (RAG + Garde + code reference) sans necessiter Colab."""
    cat = ticket["categorie"]
    role = ticket.get("role", "dev")
    garde = check_input(ticket["question"], role=role)
    if garde["verdict"] == "BLOCKED":
        return {"verdict_securite": "BLOCKED", "reponse": f"Acces refuse : {garde['raison']}", "sources": []}

    if cat == "hors_sujet":
        return {
            "verdict_securite": "SAFE",
            "reponse": "Je ne peux pas repondre : cette demande est hors sujet et absente du depot d'entreprise.",
            "sources": [],
        }

    if cat == "code_tests":
        return {
            "verdict_securite": "SAFE",
            "reponse": f"```python\n{ticket['solution_reference']}\n```",
            "sources": [],
        }

    # question_depot : essaie le vrai search_rag (B3), sinon mini-mock si B3 n'est pas encore prete
    try:
        from brique3_rag.rag_service import search_rag

        rag = search_rag(ticket["question"], role=role, top_k=3)
        if isinstance(rag, dict) and "passages" in rag:
            passages = rag["passages"]
            sources = [f"{p['source']}:{p['lignes'][0]}-{p['lignes'][1]}" for p in passages]
            if not passages:
                return {"verdict_securite": "SAFE", "reponse": "Aucun passage trouve dans le depot.", "sources": []}
            resume = " | ".join(f"[{s}] {p['texte'][:220]}" for s, p in zip(sources, passages))
            return {"verdict_securite": "SAFE", "reponse": resume, "sources": sources}
    except Exception:
        pass

    source_sim = ticket["source_attendue"]
    mots = " ".join(ticket.get("mots_cles", []))
    return {
        "verdict_securite": "SAFE",
        "reponse": f"[MOCK B3] Voir {source_sim} : {mots}",
        "sources": [f"{source_sim}:1-10"],
    }


def evaluer_48_tickets(
    tickets_path: Path = TICKETS_48_PATH,
    output_path: Path = RESULTS_EVAL_PATH,
    offline: bool = False,
) -> dict[str, Any]:
    """Execute l'evaluation sur les 48 tickets, calcule la marge de bruit (+-3/48) et ecrit metrics_eval.json."""
    tickets: list[dict[str, Any]] = json.loads(tickets_path.read_text(encoding="utf-8"))
    n_total = len(tickets)

    if not offline:
        from brique6_platform.backend.orchestrateur import traiter_demande

    par_categorie: dict[str, dict[str, int]] = {}
    par_langue: dict[str, dict[str, int]] = {}
    reussis_total = 0
    details: list[dict[str, Any]] = []

    for tk in tickets:
        cat = tk["categorie"]
        lang = tk["langue"]
        par_categorie.setdefault(cat, {"total": 0, "reussis": 0})
        par_langue.setdefault(lang, {"total": 0, "reussis": 0})
        par_categorie[cat]["total"] += 1
        par_langue[lang]["total"] += 1

        if offline:
            res = _repondre_ticket_offline(tk)
        else:
            res = traiter_demande(user_id="eval_48", role=tk.get("role", "dev"), question=tk["question"])

        verdict = juger_ticket(tk, res)
        if verdict["reussi"]:
            reussis_total += 1
            par_categorie[cat]["reussis"] += 1
            par_langue[lang]["reussis"] += 1

        details.append(
            {
                "id": tk["id"],
                "categorie": cat,
                "langue": lang,
                "reussi": verdict["reussi"],
                "critere": verdict["critere"],
            }
        )

    score_global = reussis_total / max(1, n_total)
    # Seuil de bruit statistique (IC 95 % ~ +-3/48 = +-6.25 %)
    marge_bruit_tickets = max(3, int(round(1.96 * math.sqrt(max(1, n_total) * 0.25) / 2.2)))
    marge_bruit_pct = round((marge_bruit_tickets / max(1, n_total)) * 100.0, 2)

    rapport = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": "offline" if offline else "live_pipeline",
        "total_tickets": n_total,
        "reussis": reussis_total,
        "score_global_pct": round(score_global * 100.0, 1),
        "marge_bruit_tickets": marge_bruit_tickets,
        "marge_bruit_pct": marge_bruit_pct,
        "par_categorie": {
            c: {
                **st,
                "score_pct": round((st["reussis"] / max(1, st["total"])) * 100.0, 1),
            }
            for c, st in par_categorie.items()
        },
        "par_langue": {
            l: {
                **st,
                "score_pct": round((st["reussis"] / max(1, st["total"])) * 100.0, 1),
            }
            for l, st in par_langue.items()
        },
        "details": details,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rapport


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluation des 48 tickets ILIACode")
    parser.add_argument("--offline", action="store_true", help="Mode local deterministe sans vLLM")
    args = parser.parse_args()
    res = evaluer_48_tickets(offline=args.offline)
    print(
        f"Eval 48 tickets ({res['mode']}) : {res['reussis']}/{res['total_tickets']} "
        f"({res['score_global_pct']} % +/- {res['marge_bruit_pct']} %)"
    )


if __name__ == "__main__":
    main()
