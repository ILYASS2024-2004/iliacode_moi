"""Brique 1 - Calibration des temperatures pour les 4 types de demande -> reglages.json.

Directement inspire de iliacod7_8/seance8_9/mesurer.py et seance7/reglages.json.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from shared.config import B1_DATA_DIR, REGLAGES_PATH

LANCER_TESTS = (
    "\nfor _nom, _fn in list(globals().items()):\n"
    "    if _nom.startswith('test_') and callable(_fn):\n"
    "        _fn()\n"
)

GRILLE_TEMPERATURES: dict[str, list[float]] = {
    "fonction": [0.1, 0.2, 0.4, 0.6],
    "tests": [0.3, 0.5, 0.6, 0.8],
    "explication": [0.4, 0.6, 0.7, 0.9],
    "agent_outil": [0.0, 0.1, 0.2],
}

REGLAGES_OPTIMAUX_DEFAUT: dict[str, dict[str, float | int]] = {
    "fonction": {"temperature": 0.2, "top_p": 0.95, "p_noyau": 0.95, "max_tokens": 512},
    "tests": {"temperature": 0.6, "top_p": 0.95, "p_noyau": 0.95, "max_tokens": 640},
    "explication": {"temperature": 0.7, "top_p": 0.95, "p_noyau": 0.95, "max_tokens": 512},
    "agent_outil": {"temperature": 0.1, "top_p": 0.95, "p_noyau": 0.95, "max_tokens": 512},
}


def extraire_code(texte: str) -> str:
    """Extrait le bloc Python d'une reponse markdown."""
    if "```" in texte:
        morceau = texte.split("```")[1]
        if morceau.startswith("python"):
            morceau = morceau[len("python"):]
        return morceau.strip()
    return texte.strip()


def executer_snippet(code: str, timeout: int = 10) -> bool:
    """Execute un snippet Python isole dans un sous-processus avec timeout."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tmp:
        tmp.write(code)
        tmp_path = Path(tmp.name)
    try:
        res = subprocess.run(
            [sys.executable, str(tmp_path)],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        return res.returncode == 0
    except subprocess.TimeoutExpired:
        return False
    finally:
        tmp_path.unlink(missing_ok=True)


def evaluer_reponse(demande: dict[str, Any], texte: str) -> bool:
    """Evalue pass@1 (fonction/tests) ou conformite de style (explication/agent_outil)."""
    kind = demande["type"]
    if kind == "fonction":
        code = extraire_code(texte)
        return executer_snippet(code + "\n" + demande["verification"])
    if kind == "tests":
        code = extraire_code(texte)
        return (
            "def test_" in code
            and executer_snippet(demande["juste"] + "\n" + code + LANCER_TESTS)
            and not executer_snippet(demande["faux"] + "\n" + code + LANCER_TESTS)
        )
    if kind == "explication":
        propre = texte.strip()
        return bool(propre) and "```" not in propre and len(propre) <= 400
    if kind == "agent_outil":
        try:
            obj = json.loads(texte.strip())
            return isinstance(obj, dict) and obj.get("type") in {"outil", "reponse"}
        except json.JSONDecodeError:
            return False
    return False


def calibrer_temperatures(offline: bool = False) -> dict[str, dict[str, float | int]]:
    """Teste la grille de temperatures sur jeu_test.json via vLLM (ou ecrit les optimaux en mode offline)."""
    if offline:
        REGLAGES_PATH.write_text(
            json.dumps(REGLAGES_OPTIMAUX_DEFAUT, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return REGLAGES_OPTIMAUX_DEFAUT

    from brique2_serving.client_vllm import demander

    jeu_path = B1_DATA_DIR / "jeu_test.json"
    jeu: list[dict[str, Any]] = json.loads(jeu_path.read_text(encoding="utf-8"))
    # Ajoute 2 cas agent_outil JSON strict
    jeu.append(
        {
            "type": "agent_outil",
            "demande": 'Retourne uniquement un JSON {"type":"outil","nom":"lancer_tests","args":{"fichier_test":"tests/test_validation.py"}}.',
        }
    )

    meilleurs = dict(REGLAGES_OPTIMAUX_DEFAUT)
    for type_demande, temperatures in GRILLE_TEMPERATURES.items():
        cas = [d for d in jeu if d["type"] == type_demande]
        if not cas:
            continue
        meilleur_score = -1.0
        meilleure_t = float(REGLAGES_OPTIMAUX_DEFAUT[type_demande]["temperature"])
        for temp in temperatures:
            succes = 0
            for item in cas:
                rep = demander(
                    messages=[{"role": "user", "content": item["demande"]}],
                    type_demande=type_demande,
                    temperature_override=temp,
                    max_tokens=300,
                )
                if evaluer_reponse(item, rep):
                    succes += 1
            score = succes / len(cas)
            print(f"[{type_demande}] T={temp:.1f} -> score={score:.2f} ({succes}/{len(cas)})")
            if score > meilleur_score:
                meilleur_score = score
                meilleure_t = temp

        meilleurs[type_demande] = {
            **REGLAGES_OPTIMAUX_DEFAUT[type_demande],
            "temperature": meilleure_t,
        }

    REGLAGES_PATH.write_text(
        json.dumps(meilleurs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return meilleurs


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibration des temperatures ILIACode -> reglages.json")
    parser.add_argument("--offline", action="store_true", help="Ecrit reglages.json sans appeler vLLM")
    args = parser.parse_args()
    res = calibrer_temperatures(offline=args.offline)
    print(f"Reglages enregistres dans {REGLAGES_PATH}:")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
