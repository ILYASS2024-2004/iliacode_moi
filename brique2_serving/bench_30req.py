"""Brique 2 - Benchmark latence (ms/token) et debit sur 1 puis 30 requetes simultanees."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from brique2_serving.client_vllm import demander
from shared.config import BRIQUE2_DIR

PROMPTS_BENCH = [
    "Explique en 3 phrases la difference entre une liste et un tuple en Python.",
    "Ecris une fonction Python est_palindrome(texte: str) -> bool.",
    "Wach t9der tchre7 liya kifach kaykhdem try/except f Python?",
    "Write a pytest unit test for a function calculating 20% VAT.",
    "Explique le role du pre-filtrage ACL dans un pipeline RAG.",
]


def _appel_chronometre(idx: int, max_tokens: int) -> dict[str, Any]:
    prompt = PROMPTS_BENCH[idx % len(PROMPTS_BENCH)]
    t0 = time.perf_counter()
    try:
        texte = demander(
            messages=[{"role": "user", "content": prompt}],
            type_demande="explication",
            max_tokens=max_tokens,
        )
        duree = time.perf_counter() - t0
        # Estimation conservative ~1.35 tokens / mot si usage non retourne
        tokens_estimes = max(1, int(len(texte.split()) * 1.35))
        return {
            "ok": True,
            "duree_s": duree,
            "tokens": tokens_estimes,
            "ms_par_token": (duree * 1000.0) / tokens_estimes,
        }
    except Exception as exc:
        return {"ok": False, "duree_s": time.perf_counter() - t0, "tokens": 0, "erreur": str(exc)}


def executer_lot(nb_requetes: int, max_tokens: int = 128) -> dict[str, Any]:
    """Lance nb_requetes appels en parallele et calcule latence et debit."""
    t_debut = time.perf_counter()
    with ThreadPoolExecutor(max_workers=nb_requetes) as pool:
        resultats = list(pool.map(lambda i: _appel_chronometre(i, max_tokens), range(nb_requetes)))
    duree_totale = time.perf_counter() - t_debut

    reussis = [r for r in resultats if r["ok"]]
    total_tokens = sum(r["tokens"] for r in reussis)
    latences = [r["duree_s"] for r in reussis]
    ms_tok = [r["ms_par_token"] for r in reussis]

    return {
        "nb_requetes": nb_requetes,
        "reussies": len(reussis),
        "echouees": nb_requetes - len(reussis),
        "duree_totale_s": round(duree_totale, 3),
        "debit_global_tok_s": round(total_tokens / max(1e-6, duree_totale), 2),
        "latence_moyenne_s": round(statistics.mean(latences), 3) if latences else 0.0,
        "latence_p95_s": round(sorted(latences)[int(0.95 * (len(latences) - 1))], 3) if latences else 0.0,
        "ms_par_token_moyen": round(statistics.mean(ms_tok), 2) if ms_tok else 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark vLLM : 1 requete puis 30 requetes simultanees")
    parser.add_argument("--max-tokens", type=int, default=128)
    parser.add_argument("--n-concurrent", type=int, default=30)
    args = parser.parse_args()

    print("1/2 - Benchmark 1 requete isolee...")
    r1 = executer_lot(1, max_tokens=args.max_tokens)
    print(json.dumps(r1, indent=2))

    print(f"2/2 - Benchmark {args.n_concurrent} requetes simultanees (Continuous Batching)...")
    r30 = executer_lot(args.n_concurrent, max_tokens=args.max_tokens)
    print(json.dumps(r30, indent=2))

    rapport = {"req_1": r1, f"req_{args.n_concurrent}": r30}
    out = BRIQUE2_DIR / "bench_results.json"
    out.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rapport enregistre dans {out}")


if __name__ == "__main__":
    main()
