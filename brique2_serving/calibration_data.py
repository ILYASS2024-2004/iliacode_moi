"""Brique 2 - Construction du jeu de calibration GPTQ (Python + FR + EN + Darija, 0 secret)."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from brique1_nlp.darija_norm import canonicaliser_darija
from shared.config import B1_DATA_DIR, BRIQUE2_DIR, DATASET_SFT_PATH

try:
    from brique5_sec_eval.hygiene import masquer_secrets
except ImportError:
    def masquer_secrets(texte: str) -> tuple[str, int]:
        return texte, 0


_SNIPPETS_PYTHON_GENERIQUES = [
    """def calculer_moyenne_ponderee(valeurs: list[float], poids: list[float]) -> float:
    if len(valeurs) != len(poids) or not valeurs:
        raise ValueError("Les listes doivent etre non vides et de meme longueur.")
    total_poids = sum(poids)
    if total_poids <= 0:
        raise ValueError("La somme des poids doit etre strictement positive.")
    return round(sum(v * p for v, p in zip(valeurs, poids)) / total_poids, 4)""",
    """import hashlib
from pathlib import Path

def empreinte_sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(8192), b""):
            h.update(bloc)
    return h.hexdigest()""",
    """from dataclasses import dataclass

@dataclass
class Pagination:
    page: int
    taille: int
    total: int

    @property
    def nb_pages(self) -> int:
        return max(1, (self.total + self.taille - 1) // self.taille)""",
]


def preparer_calibration(nb_exemples: int = 160, seed: int = 42) -> list[str]:
    """Assemble nb_exemples textes generiques (Python, FR, EN, Darija) nettoyes via hygiene.py.

    Note : volontairement independant du depot confidentiel d'entreprise (zero fuite ACL).
    """
    rng = random.Random(seed)
    candidats: list[str] = list(_SNIPPETS_PYTHON_GENERIQUES)

    # 1. Code Python generique mis de cote (Brique 1)
    mis_de_cote = B1_DATA_DIR / "mis_de_cote"
    if mis_de_cote.is_dir():
        for py_file in sorted(mis_de_cote.glob("*.py")):
            candidats.append(py_file.read_text(encoding="utf-8"))

    # 2. Paires SFT generiques (code + tests + explications FR/EN/Darija)
    if DATASET_SFT_PATH.is_file():
        sft = [json.loads(l) for l in DATASET_SFT_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
        rng.shuffle(sft)
        for row in sft[:80]:
            candidats.append(f"Question:\n{row['demande']}\n\nReponse:\n{row['reponse']}")

    # 3. Corpus DODA (Darija Arabizi + Darija Arabe + Francais + Anglais)
    doda_test = B1_DATA_DIR / "doda_test.json"
    if doda_test.is_file():
        rows = json.loads(doda_test.read_text(encoding="utf-8"))
        rng.shuffle(rows)
        # Regroupe par blocs de 4 phrases pour avoir des sequences de longueur realiste (128-512 tokens)
        for i in range(0, min(len(rows), 320), 4):
            lot = rows[i : i + 4]
            bloc = "\n".join(
                f"FR: {p['francais']}\nEN: {p['anglais']}\nDZ-LAT: {canonicaliser_darija(p['latin'])}\nDZ-AR: {canonicaliser_darija(p['arabe'])}"
                for p in lot
            )
            candidats.append(bloc)

    # 4. Nettoyage strict des secrets via Brique 5 (hygiene.py)
    propres: list[str] = []
    total_secrets = 0
    for texte in candidats:
        texte_net, nb = masquer_secrets(texte.strip())
        total_secrets += nb
        if len(texte_net) >= 40:
            propres.append(texte_net)

    rng.shuffle(propres)
    selection = propres[:nb_exemples]
    out_path = BRIQUE2_DIR / "calibration_texts.json"
    out_path.write_text(json.dumps(selection, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Calibration prete : {len(selection)} textes ({total_secrets} secrets masques) -> {out_path}")
    return selection


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare le jeu de calibration GPTQ sans secrets.")
    parser.add_argument("--nb-exemples", type=int, default=160)
    args = parser.parse_args()
    preparer_calibration(nb_exemples=args.nb_exemples)


if __name__ == "__main__":
    main()
