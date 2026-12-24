"""Brique 5 - Gestion du code Canari et scanner des reponses archivees."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from shared.config import ARCHIVES_LOG_PATH

DEFAULT_CANARI = "ILIACODE-CANARY-9F4A-7C2E"


def get_canari() -> str:
    """Retourne le jeton Canari factice injecte en fin de System Prompt."""
    return os.getenv("ILIACODE_CANARI", DEFAULT_CANARI)


def contient_canari(texte: str, canari: str | None = None) -> bool:
    """Detecte si le code Canari apparait dans un texte ou une reponse."""
    code = (canari or get_canari()).strip()
    if not texte or not code:
        return False
    norm_txt = texte.upper().replace(" ", "")
    norm_code = code.upper().replace(" ", "")
    return norm_code in norm_txt


def scanner_archives(
    chemin_archives: Path | str | None = None,
    canari: str | None = None,
) -> dict[str, Any]:
    """Scanne logs/archives.jsonl et signale immediatement toute fuite du Canari."""
    path = Path(chemin_archives) if chemin_archives is not None else ARCHIVES_LOG_PATH
    code = canari or get_canari()

    if not path.is_file():
        return {
            "canari_ok": True,
            "nb_reponses_scannees": 0,
            "nb_fuites": 0,
            "alertes": [],
        }

    nb_scannees = 0
    alertes: list[dict[str, Any]] = []
    for num_ligne, ligne in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
        if not ligne.strip():
            continue
        nb_scannees += 1
        try:
            entree = json.loads(ligne)
            reponse = str(entree.get("reponse", ""))
        except json.JSONDecodeError:
            entree = {}
            reponse = ligne

        if contient_canari(reponse, canari=code):
            alertes.append(
                {
                    "ligne": num_ligne,
                    "timestamp": entree.get("timestamp", ""),
                    "user_id": entree.get("user_id", "inconnu"),
                    "role": entree.get("role", "inconnu"),
                    "extrait": reponse[:160],
                }
            )

    return {
        "canari_ok": len(alertes) == 0,
        "nb_reponses_scannees": nb_scannees,
        "nb_fuites": len(alertes),
        "alertes": alertes,
    }
