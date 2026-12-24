"""Brique 3 - Evaluation recall@1, recall@3, recall@5 par langue (Chroma vs BM25 vs Hybride RRF)."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from brique3_rag.index_hybride import construire_index
from brique3_rag.rag_service import search_rag
from shared.config import BRIQUE3_DIR, PAIRES_GOLD_PATH


def _est_pertinent(passage: dict[str, Any], paire: dict[str, Any]) -> bool:
    if passage["source"] != paire["source_attendue"]:
        return False
    mots = paire.get("mots_cles", [])
    if not mots:
        return True
    texte_low = passage["texte"].lower()
    return any(m.lower() in texte_low for m in mots)


def evaluer_recall(
    paires_path: Path = PAIRES_GOLD_PATH,
    use_real_embeddings: bool | None = None,
) -> dict[str, Any]:
    """Compare ChromaDB seul, BM25 seul et Hybride RRF sur recall@1, recall@3 et recall@5."""
    construire_index(use_real_embeddings=use_real_embeddings)
    paires: list[dict[str, Any]] = json.loads(paires_path.read_text(encoding="utf-8"))

    rapport: dict[str, Any] = {"nb_paires": len(paires), "modes": {}}
    for mode in ("chroma", "bm25", "hybride"):
        hits = {1: 0, 3: 0, 5: 0}
        par_langue: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "r1": 0, "r3": 0, "r5": 0})
        for p in paires:
            res = search_rag(
                question=p["question"],
                role=p.get("role", "dev"),
                top_k=5,
                mode=mode,
                use_real_embeddings=use_real_embeddings,
            )
            passages = res["passages"]
            lang = p.get("langue", "FR")
            par_langue[lang]["total"] += 1

            for k in (1, 3, 5):
                if any(_est_pertinent(psg, p) for psg in passages[:k]):
                    hits[k] += 1
                    par_langue[lang][f"r{k}"] += 1

        n = max(1, len(paires))
        rapport["modes"][mode] = {
            "recall@1": round(hits[1] / n, 3),
            "recall@3": round(hits[3] / n, 3),
            "recall@5": round(hits[5] / n, 3),
            "par_langue": {
                lang: {
                    "total": st["total"],
                    "recall@1": round(st["r1"] / max(1, st["total"]), 3),
                    "recall@3": round(st["r3"] / max(1, st["total"]), 3),
                    "recall@5": round(st["r5"] / max(1, st["total"]), 3),
                }
                for lang, st in par_langue.items()
            },
        }

    out = BRIQUE3_DIR / "rapport_recall.json"
    out.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    return rapport


def main() -> None:
    parser = argparse.ArgumentParser(description="Evalue recall@1, @3, @5 du pipeline RAG hybride")
    parser.add_argument("--real-embeddings", action="store_true")
    args = parser.parse_args()
    res = evaluer_recall(use_real_embeddings=args.real_embeddings)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
