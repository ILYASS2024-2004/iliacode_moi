"""Brique 6 - Memoire resumee asynchrone par utilisateur et par role (Rolling Summary)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from brique2_serving.client_vllm import demander, obtenir_modele_base
from brique5_sec_eval.hygiene import masquer_secrets
from shared.config import SESSIONS_DIR


def _safe_id(val: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", (val or "user").strip())[:48] or "user"


def _session_file(user_id: str, role: str) -> Path:
    return SESSIONS_DIR / f"memory_{_safe_id(user_id)}_{_safe_id(role)}.json"


def get_memory_details(user_id: str, role: str) -> dict[str, Any]:
    """Retourne l'etat complet du resume memoire isole par (user_id, role)."""
    fichier = _session_file(user_id, role)
    if not fichier.is_file():
        return {"user_id": user_id, "role": role, "resume": "", "tours": 0, "updated_at": None}
    try:
        data = json.loads(fichier.read_text(encoding="utf-8"))
        return {
            "user_id": user_id,
            "role": role,
            "resume": str(data.get("resume", "")),
            "tours": int(data.get("tours", 0)),
            "updated_at": data.get("updated_at"),
        }
    except json.JSONDecodeError:
        return {"user_id": user_id, "role": role, "resume": "", "tours": 0, "updated_at": None}


def get_memory(user_id: str, role: str) -> str:
    """Retourne uniquement la chaine de resume (injectee apres le System Prompt fixe)."""
    return get_memory_details(user_id, role)["resume"]


def _resumer_local_fallback(ancien_resume: str, question: str, reponse: str) -> str:
    """Resume concis deterministe (~150 mots max) si le serveur vLLM Colab est hors ligne."""
    morceau_q = " ".join(question.split())[:140]
    morceau_r = " ".join(reponse.split())[:200]
    entree = f"- Demande: {morceau_q} -> Reponse: {morceau_r}"
    lignes = [l for l in ancien_resume.splitlines() if l.strip()] if ancien_resume else []
    lignes.append(entree)
    # Garde au plus les 4 derniers points (~150 mots max)
    texte = "\n".join(lignes[-4:])
    mots = texte.split()
    if len(mots) > 150:
        texte = " ".join(mots[-150:])
    return texte


def update_memory_async(user_id: str, role: str, question: str, reponse: str) -> dict[str, Any]:
    """Met a jour le Rolling Summary en arriere-plan (via vLLM T=0.1, max_tokens=200 ou fallback local)."""
    etat = get_memory_details(user_id, role)
    ancien_resume = etat["resume"]
    q_net, _ = masquer_secrets(question)
    r_net, _ = masquer_secrets(reponse)

    prompt = (
        "Tu mets a jour la memoire de conversation en 3 a 5 tirets courts en texte simple (150 mots max). "
        "INTERDIT d'ecrire uniquement un bloc de code ```. "
        "Conserve exactement les noms de fonctions, signatures, fichiers et bugs discutes, sans inventer ni recopier de secret.\n"
        f"Ancien resume:\n{ancien_resume or '(vide)'}\n"
        f"Nouvelle question: {q_net}\n"
        f"Nouvelle reponse: {r_net[:600]}"
    )

    try:
        nouveau_resume = demander(
            messages=[{"role": "user", "content": prompt}],
            type_demande="explication",
            modele=obtenir_modele_base(),
            temperature_override=0.1,
            max_tokens=200,
        ).strip()
        # Si le modele a repondu uniquement par un bloc de code, utilise le resume factuel deterministe
        if not nouveau_resume or nouveau_resume.startswith("```"):
            nouveau_resume = _resumer_local_fallback(ancien_resume, q_net, r_net)
    except Exception:
        nouveau_resume = _resumer_local_fallback(ancien_resume, q_net, r_net)

    nouveau_resume, _ = masquer_secrets(nouveau_resume)
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "user_id": user_id,
        "role": role,
        "resume": nouveau_resume,
        "tours": etat["tours"] + 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _session_file(user_id, role).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def reset_memory(user_id: str, role: str) -> None:
    """Reinitialise la session memoire d'un utilisateur pour un role donne."""
    fichier = _session_file(user_id, role)
    if fichier.is_file():
        fichier.unlink()
