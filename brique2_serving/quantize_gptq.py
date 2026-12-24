"""Brique 2 - Quantification INT4 MANUELLE par GPTQ sur moteur_darija/ -> moteur_darija_gptq/.

Conserve embed_tokens (E) et lm_head (U) en FP16 pour preserver les +399 tokens darija.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from brique2_serving.calibration_data import preparer_calibration
from shared.config import BASE_HF_MODEL, MOTEUR_DARIJA_DIR, MOTEUR_GPTQ_DIR

PAD_TOKEN_ID_QWEN = 151643


def quantiser_gptq(
    source_model: str | Path | None = None,
    output_dir: str | Path = MOTEUR_GPTQ_DIR,
    bits: int = 4,
    group_size: int = 128,
    nb_exemples: int = 160,
    max_seq_len: int = 512,
) -> Path:
    """Execute la quantification GPTQ INT4 manuelle (gptqmodel ou auto_gptq)."""
    import torch
    from transformers import AutoTokenizer

    src = Path(source_model) if source_model else (
        MOTEUR_DARIJA_DIR if MOTEUR_DARIJA_DIR.is_dir() else Path(BASE_HF_MODEL)
    )
    src_str = str(src) if src.exists() else str(source_model or BASE_HF_MODEL)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    print(f"[GPTQ] Modele source : {src_str}")
    print(f"[GPTQ] Destination   : {out_path} (bits={bits}, group_size={group_size})")

    tokenizer = AutoTokenizer.from_pretrained(src_str, trust_remote_code=False)
    textes = preparer_calibration(nb_exemples=nb_exemples)

    calibration_dataset = [
        tokenizer(t, truncation=True, max_length=max_seq_len)
        for t in textes
    ]

    try:
        from gptqmodel import GPTQModel, QuantizeConfig

        quant_config = QuantizeConfig(
            bits=bits,
            group_size=group_size,
            desc_act=False,
            sym=True,
        )
        model = GPTQModel.load(src_str, quantize_config=quant_config)
        model.quantize(calibration_dataset, batch_size=1)
        model.save(str(out_path))
        moteur_util = "gptqmodel"
    except ImportError:
        from auto_gptq import AutoGPTQForCausalLM, BaseQuantizeConfig  # type: ignore

        quant_config = BaseQuantizeConfig(
            bits=bits,
            group_size=group_size,
            desc_act=False,
            sym=True,
        )
        model = AutoGPTQForCausalLM.from_pretrained(
            src_str,
            quantize_config=quant_config,
            torch_dtype=torch.float16,
        )
        model.quantize(calibration_dataset, batch_size=1)
        model.save_quantized(str(out_path), use_safetensors=True)
        moteur_util = "auto_gptq"

    tokenizer.save_pretrained(out_path)

    # Verifie pad_token_id dans config.json pour ne jamais masquer un token darija
    cfg_file = out_path / "config.json"
    if cfg_file.is_file():
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        cfg["pad_token_id"] = PAD_TOKEN_ID_QWEN
        cfg_file.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    taille_go = round(sum(f.stat().st_size for f in out_path.rglob("*") if f.is_file()) / (1024**3), 2)
    meta = {
        "source_model": src_str,
        "output_dir": str(out_path),
        "backend": moteur_util,
        "bits": bits,
        "group_size": group_size,
        "nb_calibration_samples": len(calibration_dataset),
        "taille_disque_go": taille_go,
    }
    (out_path / "gptq_summary.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[GPTQ] Termine via {moteur_util} -> {out_path} ({taille_go} Go)")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Quantification INT4 manuelle GPTQ -> moteur_darija_gptq/")
    parser.add_argument("--source", default=None, help="Chemin moteur_darija/ ou ID Hugging Face")
    parser.add_argument("--output", default=str(MOTEUR_GPTQ_DIR))
    parser.add_argument("--bits", type=int, default=4)
    parser.add_argument("--group-size", type=int, default=128)
    parser.add_argument("--nb-exemples", type=int, default=160)
    args = parser.parse_args()
    quantiser_gptq(
        source_model=args.source,
        output_dir=args.output,
        bits=args.bits,
        group_size=args.group_size,
        nb_exemples=args.nb_exemples,
    )


if __name__ == "__main__":
    main()
