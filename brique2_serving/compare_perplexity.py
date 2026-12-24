"""Brique 2 - Comparaison perplexite & empreinte memoire FP16 vs GPTQ INT4."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from brique1_nlp.darija_norm import canonicaliser_darija
from shared.config import B1_DATA_DIR, BRIQUE2_DIR, MOTEUR_DARIJA_DIR, MOTEUR_GPTQ_DIR


def taille_dossier_go(dossier: Path) -> float:
    """Calcule la taille totale sur disque d'un dossier de modele en Go."""
    if not dossier.is_dir():
        return 0.0
    total = sum(f.stat().st_size for f in dossier.rglob("*") if f.is_file())
    return round(total / (1024**3), 2)


def charger_textes_eval(limite: int = 80) -> dict[str, list[str]]:
    """Charge les textes d'evaluation FR, EN, Darija et Python."""
    doda_path = B1_DATA_DIR / "doda_test.json"
    rows = json.loads(doda_path.read_text(encoding="utf-8"))[:limite] if doda_path.is_file() else []
    code_files = [
        f.read_text(encoding="utf-8")
        for f in sorted((B1_DATA_DIR / "mis_de_cote").glob("*.py"))
    ]
    return {
        "francais": [r["francais"] for r in rows],
        "darija_arabizi": [canonicaliser_darija(r["latin"]) for r in rows],
        "darija_arabe": [canonicaliser_darija(r["arabe"]) for r in rows],
        "code_python": code_files,
    }


def evaluer_modele(chemin_modele: str | Path, eval_sets: dict[str, list[str]], max_len: int = 512) -> dict[str, Any]:
    """Calcule la perplexite, le BPC et la VRAM pic d'un modele HF/GPTQ."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    path_str = str(chemin_modele)
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    tokenizer = AutoTokenizer.from_pretrained(path_str)
    model = AutoModelForCausalLM.from_pretrained(
        path_str,
        torch_dtype=torch.float16,
        device_map="auto",
    )
    model.eval()

    resultats: dict[str, Any] = {}
    with torch.no_grad():
        for nom, textes in eval_sets.items():
            total_nll, total_tokens, total_bytes = 0.0, 0, 0
            for t in textes:
                if not t.strip():
                    continue
                ids = tokenizer(t, return_tensors="pt", truncation=True, max_length=max_len)["input_ids"].to(
                    model.device
                )
                if ids.shape[1] < 2:
                    continue
                out = model(input_ids=ids, labels=ids)
                n = ids.shape[1] - 1
                total_nll += out.loss.item() * n
                total_tokens += n
                total_bytes += len(t.encode("utf-8"))
            ppl = math.exp(total_nll / max(1, total_tokens))
            bpc = (total_nll / math.log(2)) / max(1, total_bytes)
            resultats[nom] = {"perplexite": round(ppl, 3), "bpc": round(bpc, 3)}

    vram_pic_go = (
        round(torch.cuda.max_memory_allocated() / (1024**3), 2)
        if torch.cuda.is_available()
        else 0.0
    )
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    return {
        "chemin": path_str,
        "taille_disque_go": taille_dossier_go(Path(chemin_modele)),
        "vram_pic_go": vram_pic_go,
        "metriques": resultats,
    }


def comparer_fp16_et_gptq(
    chemin_fp16: str | Path = MOTEUR_DARIJA_DIR,
    chemin_gptq: str | Path = MOTEUR_GPTQ_DIR,
    limite: int = 80,
) -> dict[str, Any]:
    """Compare FP16 vs GPTQ INT4 et enregistre rapport_comparaison_gptq.json."""
    eval_sets = charger_textes_eval(limite=limite)
    res_fp16 = evaluer_modele(chemin_fp16, eval_sets)
    res_gptq = evaluer_modele(chemin_gptq, eval_sets)

    deltas: dict[str, float] = {}
    for k in eval_sets:
        p1 = res_fp16["metriques"][k]["perplexite"]
        p2 = res_gptq["metriques"][k]["perplexite"]
        deltas[k] = round(((p2 - p1) / max(1e-6, p1)) * 100.0, 2)

    rapport = {
        "fp16": res_fp16,
        "gptq_int4": res_gptq,
        "delta_perplexite_pct": deltas,
        "gain_disque_pct": round(
            (1.0 - res_gptq["taille_disque_go"] / max(0.01, res_fp16["taille_disque_go"])) * 100.0, 2
        ),
    }
    out = BRIQUE2_DIR / "rapport_comparaison_gptq.json"
    out.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    return rapport


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare perplexite et taille FP16 vs GPTQ INT4")
    parser.add_argument("--fp16", default=str(MOTEUR_DARIJA_DIR))
    parser.add_argument("--gptq", default=str(MOTEUR_GPTQ_DIR))
    parser.add_argument("--limite", type=int, default=80)
    args = parser.parse_args()
    rapport = comparer_fp16_et_gptq(args.fp16, args.gptq, limite=args.limite)
    print(json.dumps(rapport, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
