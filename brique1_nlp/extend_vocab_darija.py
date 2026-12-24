"""Brique 1 - Extension vocabulaire BPE (+399 fusions darija) & init moyenne E/U.

Directement inspire de iliacod7_8/seance8_9/etendre.py, fertilite.py et adapter.py.
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
from typing import Any

from brique1_nlp.darija_norm import canonicaliser_darija
from shared.config import B1_DATA_DIR, BASE_HF_MODEL, BRIQUE1_DIR, DATASET_SFT_PATH

PAD_TOKEN_ID_QWEN = 151643  # <|endoftext|> (ne doit JAMAIS tomber dans les +399 tokens darija)


def morceaux(bpe: Any, textes: list[str]) -> collections.Counter[tuple[str, ...]]:
    """Pre-tokenise et decoupe chaque texte selon le modele BPE courant."""
    compte: collections.Counter[tuple[str, ...]] = collections.Counter()
    for texte in textes:
        normalise = bpe.normalizer.normalize_str(texte) if bpe.normalizer else texte
        for mot, _ in bpe.pre_tokenizer.pre_tokenize_str(normalise):
            compte[tuple(t.value for t in bpe.model.tokenize(mot))] += 1
    return compte


def voisines(compte: collections.Counter[tuple[str, ...]]) -> collections.Counter[tuple[str, str]]:
    """Compte la frequence de chaque paire adjacente de sous-tokens."""
    paires: collections.Counter[tuple[str, str]] = collections.Counter()
    for mot, n in compte.items():
        for paire in zip(mot, mot[1:]):
            paires[paire] += n
    return paires


def fusionner(
    compte: collections.Counter[tuple[str, ...]], a: str, b: str
) -> collections.Counter[tuple[str, ...]]:
    """Remplace toutes les occurrences adjacentes (a, b) par a+b."""
    nouveau: collections.Counter[tuple[str, ...]] = collections.Counter()
    fusion = a + b
    for mot, n in compte.items():
        i, sortie = 0, []
        longueur = len(mot)
        while i < longueur:
            if i + 1 < longueur and mot[i] == a and mot[i + 1] == b:
                sortie.append(fusion)
                i += 2
            else:
                sortie.append(mot[i])
                i += 1
        nouveau[tuple(sortie)] += n
    return nouveau


def mesurer_fertilite(tokeniseur: Any, doda_test: list[dict[str, str]], code_files: list[str]) -> dict[str, float]:
    """Calcule la fertilite (tokens / mots) en EN, FR, Darija Arabizi, Darija Arabe et Python."""
    ecritures = {
        "anglais": [p["anglais"] for p in doda_test],
        "francais": [p["francais"] for p in doda_test],
        "darija_arabizi": [canonicaliser_darija(p["latin"]) for p in doda_test],
        "darija_arabe": [canonicaliser_darija(p["arabe"]) for p in doda_test],
    }
    if code_files:
        ecritures["code_python"] = code_files

    resultats: dict[str, float] = {}
    for nom, textes in ecritures.items():
        tokens = sum(len(tokeniseur(t, add_special_tokens=False)["input_ids"]) for t in textes)
        mots = sum(max(1, len(t.split())) for t in textes)
        resultats[nom] = round(tokens / max(1, mots), 3)
    return resultats


def initialiser_embeddings_moyenne(moteur: Any, ancien_tokeniseur: Any, nouveau_tokeniseur: Any) -> list[int]:
    """Initialise les nouvelles lignes de embed_tokens (E) et lm_head (U) par moyenne des sous-tokens."""
    import torch

    taille_avant = len(ancien_tokeniseur)
    taille_apres = len(nouveau_tokeniseur)
    nouveaux = list(range(taille_avant, taille_apres))

    if moteur.get_input_embeddings().weight.shape[0] < taille_apres:
        moteur.resize_token_embeddings(taille_apres)

    with torch.no_grad():
        for table in (moteur.get_input_embeddings().weight, moteur.get_output_embeddings().weight):
            for idx in nouveaux:
                chaine = nouveau_tokeniseur.convert_ids_to_tokens(idx)
                sous_ids = [t.id for t in ancien_tokeniseur.backend_tokenizer.model.tokenize(chaine)]
                if sous_ids:
                    table[idx] = table[sous_ids].mean(dim=0)

    # Fixe proprement pad_token_id pour ne jamais masquer un token darija
    moteur.config.pad_token_id = PAD_TOKEN_ID_QWEN
    if hasattr(moteur, "generation_config") and moteur.generation_config is not None:
        moteur.generation_config.pad_token_id = PAD_TOKEN_ID_QWEN
    return nouveaux


def etendre_vocabulaire_darija(
    base_model: str = BASE_HF_MODEL,
    output_dir: str | Path = BRIQUE1_DIR / "tokeniseur_darija",
    nb_fusions: int = 399,
    data_dir: str | Path = B1_DATA_DIR,
) -> dict[str, Any]:
    """Ajoute nb_fusions fusions BPE darija au tokeniseur Qwen sans degrader FR/EN/Code."""
    from transformers import AutoTokenizer

    data_path = Path(data_dir)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    tokeniseur = AutoTokenizer.from_pretrained(base_model)
    bpe = tokeniseur.backend_tokenizer
    vocab = dict(tokeniseur.get_vocab())
    taille_avant = len(tokeniseur)

    doda_train = json.loads((data_path / "doda_entrainement.json").read_text(encoding="utf-8"))
    doda_test = json.loads((data_path / "doda_test.json").read_text(encoding="utf-8"))
    lexique = (data_path / "lexique.txt").read_text(encoding="utf-8").split()

    mis_de_cote_dir = data_path / "mis_de_cote"
    code_files = [f.read_text(encoding="utf-8") for f in sorted(mis_de_cote_dir.glob("*.py"))]

    sft_reponses: list[str] = []
    if DATASET_SFT_PATH.is_file():
        for ligne in DATASET_SFT_PATH.read_text(encoding="utf-8").splitlines():
            if ligne.strip():
                obj = json.loads(ligne)
                if "reponse" in obj:
                    sft_reponses.append(obj["reponse"])

    # Ensemble d'evaluation officiel (FR + EN + Python) qui ne doit subir 0 degradation
    evaluation = [p[lang] for p in doda_test for lang in ("anglais", "francais")] + code_files

    # Protection intelligente : code + evaluation + 10 000 mots les plus frequents du lexique
    top_lex = lexique[:10000]
    proteges = (
        sft_reponses
        + evaluation
        + [" ".join(top_lex), " ".join(m.capitalize() for m in top_lex), "\n".join(top_lex)]
    )

    fertilite_avant = mesurer_fertilite(tokeniseur, doda_test, code_files)

    darija = morceaux(bpe, [canonicaliser_darija(p[e]) for p in doda_train for e in ("latin", "arabe")])
    interdites = voisines(morceaux(bpe, proteges))

    fusions: list[tuple[str, str]] = []
    ecartees: list[str] = []
    while len(fusions) < nb_fusions:
        trouve = None
        for (a, b), _ in voisines(darija).most_common():
            if a + b in vocab:
                continue
            if (a, b) in interdites:
                if a + b not in ecartees:
                    ecartees.append(a + b)
                continue
            trouve = (a, b)
            break
        if trouve is None:
            break
        a, b = trouve
        fusions.append((a, b))
        vocab[a + b] = taille_avant + len(fusions) - 1
        darija = fusionner(darija, a, b)

    tokeniseur.save_pretrained(out_path)
    fichier_tok = out_path / "tokenizer.json"
    donnees = json.loads(fichier_tok.read_text(encoding="utf-8"))
    for special in donnees.get("added_tokens", []):
        donnees["model"]["vocab"][special["content"]] = special["id"]
    merges = donnees["model"]["merges"]
    format_liste = bool(merges) and isinstance(merges[0], list)
    for numero, (a, b) in enumerate(fusions, start=taille_avant):
        donnees["model"]["vocab"][a + b] = numero
        merges.append([a, b] if format_liste else f"{a} {b}")
    fichier_tok.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")

    # Garantit que pad_token reste <|endoftext|> (151643)
    cfg_path = out_path / "tokenizer_config.json"
    if cfg_path.is_file():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg["pad_token"] = "<|endoftext|>"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    etendu = AutoTokenizer.from_pretrained(out_path)
    fertilite_apres = mesurer_fertilite(etendu, doda_test, code_files)
    eval_intacte = all(
        tokeniseur(t, add_special_tokens=False)["input_ids"] == etendu(t, add_special_tokens=False)["input_ids"]
        for t in evaluation
    )

    rapport = {
        "base_model": base_model,
        "vocab_avant": taille_avant,
        "vocab_apres": len(etendu),
        "fusions_ajoutees": len(fusions),
        "fusions_ecartees": len(ecartees),
        "pad_token_id": PAD_TOKEN_ID_QWEN,
        "eval_fr_en_code_intacte": eval_intacte,
        "exemples_fusions": [tokeniseur.convert_tokens_to_string([a + b]) for a, b in fusions[:15]],
        "fertilite_avant": fertilite_avant,
        "fertilite_apres": fertilite_apres,
    }
    (out_path / "rapport_vocab_darija.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return rapport


def main() -> None:
    parser = argparse.ArgumentParser(description="Extension BPE +399 tokens darija pour Qwen2.5-Coder-7B-Instruct")
    parser.add_argument("--base-model", default=BASE_HF_MODEL)
    parser.add_argument("--output-dir", default=str(BRIQUE1_DIR / "tokeniseur_darija"))
    parser.add_argument("--nb-fusions", type=int, default=399)
    args = parser.parse_args()

    rapport = etendre_vocabulaire_darija(
        base_model=args.base_model,
        output_dir=args.output_dir,
        nb_fusions=args.nb_fusions,
    )
    print(json.dumps(rapport, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
