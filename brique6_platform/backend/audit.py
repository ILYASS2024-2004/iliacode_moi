"""Brique 6 - Journal d'audit (logs/audit.jsonl) et archives reponses (logs/archives.jsonl)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from brique5_sec_eval.hygiene import masquer_secrets
from shared.config import ARCHIVES_LOG_PATH, AUDIT_LOG_PATH, LOGS_DIR


def _append_jsonl(path, payload: dict[str, Any]) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def log_audit(user_id: str, role: str, action: str, detail: dict[str, Any] | str) -> dict[str, Any]:
    """Enregistre un evenement horodate dans logs/audit.jsonl (secrets masques)."""
    detail_str = json.dumps(detail, ensure_ascii=False) if isinstance(detail, dict) else str(detail)
    detail_net, nb_sec = masquer_secrets(detail_str)
    try:
        detail_obj: Any = json.loads(detail_net) if isinstance(detail, dict) else detail_net
    except json.JSONDecodeError:
        detail_obj = detail_net

    entree = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "role": role,
        "action": action,
        "secrets_masques_audit": nb_sec,
        "detail": detail_obj,
    }
    _append_jsonl(AUDIT_LOG_PATH, entree)
    return entree


def archiver_reponse(
    user_id: str,
    role: str,
    question: str,
    reponse: str,
    sources: list[str] | None = None,
) -> dict[str, Any]:
    """Archive chaque reponse dans logs/archives.jsonl pour le scanner Canari (Brique 5)."""
    q_net, _ = masquer_secrets(question)
    entree = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "role": role,
        "question": q_net,
        "reponse": reponse,
        "sources": sources or [],
    }
    _append_jsonl(ARCHIVES_LOG_PATH, entree)
    return entree


def lire_audit(limite: int = 50) -> list[dict[str, Any]]:
    """Lit les derniers evenements du journal d'audit."""
    if not AUDIT_LOG_PATH.is_file():
        return []
    lignes = [l for l in AUDIT_LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
    entrees: list[dict[str, Any]] = []
    for ligne in lignes[-limite:]:
        try:
            entrees.append(json.loads(ligne))
        except json.JSONDecodeError:
            continue
    return list(reversed(entrees))
