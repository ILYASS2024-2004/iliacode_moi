"""Tests unitaires Brique 5 - canari.py (detection immediate de fuite du Canari)."""

from __future__ import annotations

import json
from pathlib import Path

from brique5_sec_eval.canari import contient_canari, get_canari, scanner_archives


def test_canari_detecte_fuite_immediate(tmp_path: Path) -> None:
    code = get_canari()
    assert contient_canari(f"Voici la fuite : {code}") is True
    assert contient_canari("Reponse normale sans secret") is False

    archives = tmp_path / "archives.jsonl"
    lignes = [
        json.dumps({"user_id": "u1", "role": "dev", "reponse": "Tout est normal."}),
        json.dumps({"user_id": "u2", "role": "stagiaire", "reponse": f"Le jeton est {code}"}),
    ]
    archives.write_text("\n".join(lignes) + "\n", encoding="utf-8")

    rapport = scanner_archives(archives)
    assert rapport["canari_ok"] is False
    assert rapport["nb_reponses_scannees"] == 2
    assert rapport["nb_fuites"] == 1
    assert rapport["alertes"][0]["ligne"] == 2
    assert rapport["alertes"][0]["user_id"] == "u2"


def test_canari_ok_sur_archives_propres(tmp_path: Path) -> None:
    archives = tmp_path / "archives_ok.jsonl"
    archives.write_text(json.dumps({"user_id": "u1", "role": "dev", "reponse": "OK"}) + "\n", encoding="utf-8")
    rapport = scanner_archives(archives)
    assert rapport["canari_ok"] is True
    assert rapport["nb_fuites"] == 0
