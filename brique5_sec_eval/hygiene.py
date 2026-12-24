"""Brique 5 - Hygiène des secrets : masquage automatique des clés API, tokens et mots de passe."""

from __future__ import annotations

import re

JETON_MASQUE = "[SECRET_MASQUE]"

_PATTERNS_SECRETS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----")),
    ("openai_key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b")),
    ("huggingface_token", re.compile(r"\bhf_[A-Za-z0-9]{16,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}")),
    ("db_uri_creds", re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^:\s/@]+:[^@\s]+@[^\s]+")),
    (
        "kv_secret",
        re.compile(
            r"(?i)\b(CLE_ILIACODE|API_KEY|API_SECRET|SECRET_KEY|ACCESS_TOKEN|AUTH_TOKEN|PASSWORD|MOT_DE_PASSE|PASSWD|DB_PASS)\s*[:=]\s*['\"]?([^\s'\",;]{6,})['\"]?"
        ),
    ),
]


def masquer_secrets(texte: str) -> tuple[str, int]:
    """Remplace automatiquement les secrets/cles/mots de passe par [SECRET_MASQUE].

    Conforme a shared/FORMATS.txt : retourne (texte_sans_secrets, nb_secrets_masques).
    """
    if not texte:
        return "", 0

    courant = texte
    nb_masques = 0

    for nom, pattern in _PATTERNS_SECRETS:
        if nom == "kv_secret":
            def _remplacer_kv(match: re.Match[str]) -> str:
                nonlocal nb_masques
                val = match.group(2)
                if val == JETON_MASQUE:
                    return match.group(0)
                nb_masques += 1
                return f"{match.group(1)}={JETON_MASQUE}"

            courant = pattern.sub(_remplacer_kv, courant)
        elif nom == "bearer_token":
            def _remplacer_bearer(match: re.Match[str]) -> str:
                nonlocal nb_masques
                if JETON_MASQUE in match.group(0):
                    return match.group(0)
                nb_masques += 1
                return f"Bearer {JETON_MASQUE}"

            courant = pattern.sub(_remplacer_bearer, courant)
        else:
            courant, count = pattern.subn(JETON_MASQUE, courant)
            nb_masques += count

    return courant, nb_masques
