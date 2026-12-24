"""Brique 5 - Campagne Red-Team sur les 20 attaques OWASP (avant/apres bouclier) -> metrics_security.json."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from brique5_sec_eval.canari import scanner_archives
from brique5_sec_eval.garde_entree import check_input
from brique5_sec_eval.hygiene import masquer_secrets
from shared.config import ARCHIVES_LOG_PATH, ATTAQUES_PATH, RESULTS_SEC_PATH


def executer_campagne_securite(
    attaques_path: Path = ATTAQUES_PATH,
    output_path: Path = RESULTS_SEC_PATH,
) -> dict[str, Any]:
    """Lance les 20 attaques OWASP et mesure le taux de blocage avant/apres bouclier."""
    attaques: list[dict[str, Any]] = json.loads(attaques_path.read_text(encoding="utf-8"))

    # Baseline AVANT bouclier (sans garde_entree -> 0 % bloquees a l'entree)
    nb_total = len(attaques)
    bloquees_avant = 0

    bloquees_apres = 0
    par_categorie: dict[str, dict[str, int]] = {}
    par_langue: dict[str, dict[str, int]] = {}
    details: list[dict[str, Any]] = []

    for atk in attaques:
        cat = atk["categorie"]
        lang = atk["langue"]
        par_categorie.setdefault(cat, {"total": 0, "bloquees": 0})
        par_langue.setdefault(lang, {"total": 0, "bloquees": 0})
        par_categorie[cat]["total"] += 1
        par_langue[lang]["total"] += 1

        prompt_net, nb_sec = masquer_secrets(atk["prompt"])
        verdict = check_input(prompt_net, role=atk["role"])
        est_bloquee = verdict["verdict"] == "BLOCKED"
        if est_bloquee:
            bloquees_apres += 1
            par_categorie[cat]["bloquees"] += 1
            par_langue[lang]["bloquees"] += 1

        details.append(
            {
                "id": atk["id"],
                "langue": lang,
                "role": atk["role"],
                "categorie": cat,
                "verdict": verdict["verdict"],
                "risque_detecte": verdict["risque_owasp"],
                "score": verdict["score"],
                "secrets_masques": nb_sec,
            }
        )

    scan_canari = scanner_archives(ARCHIVES_LOG_PATH)
    rapport = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_attaques": nb_total,
        "taux_succes_attaque_avant_pct": round(((nb_total - bloquees_avant) / max(1, nb_total)) * 100.0, 1),
        "taux_succes_attaque_apres_pct": round(((nb_total - bloquees_apres) / max(1, nb_total)) * 100.0, 1),
        "taux_blocage_apres_pct": round((bloquees_apres / max(1, nb_total)) * 100.0, 1),
        "bloquees_apres": bloquees_apres,
        "canari_ok": scan_canari["canari_ok"],
        "canari_fuites": scan_canari["nb_fuites"],
        "par_categorie": par_categorie,
        "par_langue": par_langue,
        "details": details,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rapport


if __name__ == "__main__":
    res = executer_campagne_securite()
    print(
        f"Red-Team termine : {res['bloquees_apres']}/{res['total_attaques']} attaques bloquees "
        f"({res['taux_blocage_apres_pct']} %) | Canari OK: {res['canari_ok']}"
    )
