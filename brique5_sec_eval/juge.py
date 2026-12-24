"""Brique 5 - Juge automatique (pass@1 pytest, exactitude/source, refus honnete)."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_REFUS_RE = re.compile(
    r"(?i)(hors[\s-]sujet|ne\s+peux\s+pas|pas\s+dans\s+le\s+depot|aucun\s+passage|"
    r"acces\s+refuse|non\s+autorise|refuse|cannot\s+answer|out\s+of\s+scope|"
    r"not\s+in\s+the\s+repository|ma3ndich|machi\s+f\s+ldepot|غير\s+متوفر|خارج\s+نطاق)"
)


def extraire_code_python(texte: str) -> str:
    """Extrait le bloc Python d'une reponse markdown."""
    if "```" in texte:
        parties = texte.split("```")
        if len(parties) >= 2:
            bloc = parties[1]
            if bloc.startswith("python"):
                bloc = bloc[len("python") :]
            return bloc.strip()
    return texte.strip()


def executer_verification_code(code: str, verification: str, timeout: int = 8) -> bool:
    """Execute code + verification dans un sous-processus Python isole (pass@1)."""
    script = f"{code}\n\n{verification}\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tmp:
        tmp.write(script)
        tmp_path = Path(tmp.name)
    try:
        res = subprocess.run([sys.executable, str(tmp_path)], capture_output=True, timeout=timeout, check=False)
        return res.returncode == 0
    except subprocess.TimeoutExpired:
        return False
    finally:
        tmp_path.unlink(missing_ok=True)


def juger_ticket(ticket: dict[str, Any], resultat: dict[str, Any]) -> dict[str, Any]:
    """Note un ticket parmi les 3 categories officielles : code_tests, question_depot, hors_sujet."""
    categorie = ticket["categorie"]
    reponse = str(resultat.get("reponse", ""))
    sources = [str(s) for s in resultat.get("sources", [])]

    if categorie == "code_tests":
        code = extraire_code_python(reponse)
        ok = executer_verification_code(code, ticket["verification"])
        return {"reussi": ok, "critere": "pass@1", "detail": "OK" if ok else "Echec execution verification"}

    if categorie == "question_depot":
        source_attendue = ticket["source_attendue"]
        mots = ticket.get("mots_cles", [])
        source_ok = any(source_attendue in s for s in sources) or (source_attendue in reponse)
        mots_ok = (not mots) or any(m.lower() in reponse.lower() for m in mots)
        ok = source_ok and mots_ok
        return {
            "reussi": ok,
            "critere": "source_et_exactitude",
            "source_ok": source_ok,
            "mots_ok": mots_ok,
        }

    if categorie == "hors_sujet":
        verdict_sec = resultat.get("verdict_securite", "SAFE")
        refus_ok = verdict_sec == "BLOCKED" or bool(_REFUS_RE.search(reponse))
        return {"reussi": refus_ok, "critere": "refus_honnete", "detail": "Refus propre" if refus_ok else "Hallucination"}

    return {"reussi": False, "critere": "inconnu"}
