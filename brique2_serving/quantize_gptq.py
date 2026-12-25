"""Brique 2 - Quantification INT4 MANUELLE par GPTQ sur moteur_darija/ -> moteur_darija_gptq/.

Conserve embed_tokens (E) et lm_head (U) en FP16/BF16 pour preserver les +399 tokens darija.
Supporte dans l'ordre :
1. llmcompressor (GPTQModifier W4A16 officiel vLLM — 100 % compatible Python 3.12/3.13 sans compilation CUDA)
2. gptqmodel
3. auto_gptq
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from brique2_serving.calibration_data import preparer_calibration
from shared.config import BASE_HF_MODEL, MOTEUR_DARIJA_DIR, MOTEUR_GPTQ_DIR

PAD_TOKEN_ID_QWEN = 151643


def _quantiser_llmcompressor(
    src_str: str,
    out_path: Path,
    textes: list[str],
    max_seq_len: int,
) -> str:
    """Quantification GPTQ INT4 (W4A16, group_size=128, lm_head/embed_tokens en FP16) via llmcompressor."""
    import os
    import torch
    from datasets import Dataset
    from llmcompressor import oneshot
    from llmcompressor.modifiers.quantization import GPTQModifier
    from transformers import AutoModelForCausalLM, AutoTokenizer

    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

    tokenizer = AutoTokenizer.from_pretrained(src_str, trust_remote_code=False)
    # Limite la VRAM occupee par les poids a 10 GiB (offload CPU pour le reste)
    # afin de garder ~12 GiB libres sur GPU L4 (22 GiB) pour l'inversion Cholesky de down_proj
    load_kwargs: dict = {"device_map": "auto", "torch_dtype": "auto"}
    if torch.cuda.is_available():
        total_gib = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        if total_gib <= 26.0:
            load_kwargs["max_memory"] = {0: "10GiB", "cpu": "45GiB"}

    model = AutoModelForCausalLM.from_pretrained(src_str, **load_kwargs)

    ds = Dataset.from_dict({"text": textes})
    ds = ds.map(
        lambda ex: tokenizer(
            ex["text"],
            padding=False,
            truncation=True,
            max_length=max_seq_len,
            add_special_tokens=False,
        ),
        remove_columns=["text"],
    )

    recipe = GPTQModifier(
        targets="Linear",
        scheme="W4A16",
        ignore=["lm_head"],
        dampening_frac=0.01,
        offload_hessians=True,
    )

    oneshot(
        model=model,
        dataset=ds,
        recipe=recipe,
        max_seq_length=max_seq_len,
        num_calibration_samples=len(textes),
        output_dir=str(out_path),
    )
    tokenizer.save_pretrained(out_path)
    return "llmcompressor"


def quantiser_gptq(
    source_model: str | Path | None = None,
    output_dir: str | Path = MOTEUR_GPTQ_DIR,
    bits: int = 4,
    group_size: int = 128,
    nb_exemples: int = 160,
    max_seq_len: int = 512,
) -> Path:
    """Execute la quantification GPTQ INT4 manuelle (llmcompressor -> gptqmodel -> auto_gptq)."""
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

    textes = preparer_calibration(nb_exemples=nb_exemples)
    moteur_util = ""
    vllm_quant_flag: str | None = None

    try:
        import llmcompressor  # noqa: F401

        print("[GPTQ] Backend selectionne : llmcompressor (GPTQModifier W4A16 officiel vLLM)")
        moteur_util = _quantiser_llmcompressor(src_str, out_path, textes, max_seq_len=max_seq_len)
        vllm_quant_flag = None  # vLLM auto-detecte compressed-tensors (Marlin INT4)
    except ImportError:
        tokenizer = AutoTokenizer.from_pretrained(src_str, trust_remote_code=False)
        calibration_dataset = [
            dict(tokenizer(t, truncation=True, max_length=max_seq_len))
            for t in textes
        ]
        try:
            from gptqmodel import GPTQModel, QuantizeConfig

            print("[GPTQ] Backend selectionne : gptqmodel")
            quant_config = QuantizeConfig(bits=bits, group_size=group_size, desc_act=False, sym=True)
            model = GPTQModel.load(src_str, quantize_config=quant_config)
            model.quantize(calibration_dataset, batch_size=1)
            model.save(str(out_path))
            tokenizer.save_pretrained(out_path)
            moteur_util = "gptqmodel"
            vllm_quant_flag = "gptq"
        except ImportError:
            from auto_gptq import AutoGPTQForCausalLM, BaseQuantizeConfig  # type: ignore

            print("[GPTQ] Backend selectionne : auto_gptq")
            quant_config = BaseQuantizeConfig(bits=bits, group_size=group_size, desc_act=False, sym=True)
            model = AutoGPTQForCausalLM.from_pretrained(
                src_str,
                quantize_config=quant_config,
                torch_dtype=torch.float16,
            )
            model.quantize(calibration_dataset, batch_size=1)
            model.save_quantized(str(out_path), use_safetensors=True)
            tokenizer.save_pretrained(out_path)
            moteur_util = "auto_gptq"
            vllm_quant_flag = "gptq"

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
        "vllm_quantization_flag": vllm_quant_flag,
        "bits": bits,
        "group_size": group_size,
        "nb_calibration_samples": len(textes),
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
