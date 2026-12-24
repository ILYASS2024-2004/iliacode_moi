"""Brique 1 - Normalisation darija/arabizi inspiree de iliacod7_8 tout en protegeant le code."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from shared.config import B1_DATA_DIR

# Mots-cles Python et techniques toujours proteges (en plus de lexique.txt)
_MOTS_TECHNIQUES_PROTEGES = {
    "def", "class", "return", "import", "from", "async", "await", "yield",
    "try", "except", "finally", "raise", "assert", "pytest", "pass", "break",
    "continue", "lambda", "with", "none", "true", "false", "self", "cls",
    "dict", "list", "tuple", "set", "str", "int", "float", "bool", "bytes",
    "http", "https", "json", "yaml", "sql", "html", "css", "utf", "ascii",
    "bash", "shell", "sh", "ssh", "push", "stash", "flush", "hash", "crash",
    "show", "shift", "short", "share", "sharp", "shape", "sheet", "shell",
    "vllm", "gptq", "lora", "chromadb", "bm25", "rrf", "acl", "owasp", "fastapi",
}

# Variantes frequentes darija/arabizi -> forme canonique
_VARIANTES_DARIJA = {
    "wash": "wach",
    "wesh": "wach",
    "wachh": "wach",
    "kifash": "kifach",
    "kifesh": "kifach",
    "3lash": "3lach",
    "3lesh": "3lach",
    "alach": "3lach",
    "chhal": "ch7al",
    "sh7al": "ch7al",
    "shhal": "ch7al",
    "mashi": "machi",
    "mchi": "machi",
    "bghit": "bghit",
    "bghet": "bghit",
    "khdam": "khdam",
    "khddam": "khdam",
    "makhdamch": "makhdamch",
    "makhdamsh": "makhdamch",
    "makaykhdamch": "makaykhdamch",
    "makaykhdamsh": "makaykhdamch",
    "chof": "chouf",
    "shof": "chouf",
    "chouf": "chouf",
    "shouf": "chouf",
    "chno": "chno",
    "shno": "chno",
    "chnou": "chno",
    "shnou": "chno",
    "achno": "achno",
    "ashno": "achno",
    "fash": "fach",
    "wla": "wla",
    "walla": "wla",
    "bzaf": "bzaf",
    "bezzaf": "bzaf",
    "bzzaf": "bzaf",
    "safi": "safi",
    "daba": "daba",
    "deba": "daba",
    "hadi": "hadi",
    "hadchi": "hadchi",
    "hadshi": "hadchi",
    "dyal": "dyal",
    "dial": "dyal",
    "mzyan": "mzyan",
    "mezyan": "mzyan",
    "mochkila": "mochkila",
    "moshkila": "mochkila",
    "mochkil": "mochkil",
    "moshkil": "mochkil",
    "l7al": "l7al",
    "lhal": "l7al",
    "7it": "7it",
    "hit": "7it",
    "9bel": "9bel",
    "qbel": "9bel",
    "3afak": "3afak",
    "afak": "3afak",
    "salam": "salam",
    "slm": "salam",
}

_INLINE_CODE_RE = re.compile(r"(`[^`]+`)")
_PATH_OR_URL_RE = re.compile(r"(?:https?://\S+|[\w.-]+/[\w./-]+|[\w.-]+\.(?:py|md|json|jsonl|txt|yml|yaml|tsx?|jsx?))")


@lru_cache(maxsize=1)
def charger_lexique() -> frozenset[str]:
    """Charge le lexique protege (lexique.txt issu de iliacod7_8) en memoire."""
    candidats = [
        B1_DATA_DIR / "lexique.txt",
        Path(__file__).resolve().with_name("lexique.txt"),
    ]
    mots = set(_MOTS_TECHNIQUES_PROTEGES)
    for chemin in candidats:
        if chemin.is_file():
            mots.update(w.lower() for w in chemin.read_text(encoding="utf-8").split() if w)
            break
    return frozenset(mots)


def _est_identifiant_code(mot: str) -> bool:
    """Detecte les identifiants Python / camelCase / snake_case / nombres purs."""
    if not mot:
        return True
    if mot.isdigit():
        return True
    if "_" in mot:
        return True
    if re.search(r"[a-z][A-Z]", mot):
        return True
    if mot.isupper() and len(mot) >= 2:
        return True
    return False


def plier_mot(mot: str) -> str:
    """Canonicalise un mot darija/arabizi sans toucher au lexique FR/EN ni au code."""
    if _est_identifiant_code(mot):
        return mot
    lower = mot.lower()
    if lower in _VARIANTES_DARIJA:
        return _VARIANTES_DARIJA[lower]
    if lower in charger_lexique():
        return mot

    # Compression des lettres repetees >= 3 fois (ex: salaaaam -> salam, bzffff -> bzf)
    reduit = re.sub(r"([^\W\d_])\1{2,}", r"\1", lower)
    if reduit in _VARIANTES_DARIJA:
        return _VARIANTES_DARIJA[reduit]
    if reduit in charger_lexique():
        return reduit

    # Harmonisation arabizi sh -> ch uniquement hors lexique FR/EN
    if re.search(r"[a-z]", reduit):
        normalise = reduit.replace("sh", "ch")
        return _VARIANTES_DARIJA.get(normalise, normalise)
    return reduit


def _normaliser_segment_hors_code(segment: str) -> str:
    """Normalise un morceau de texte hors blocs ``` et hors code inline `...`."""
    # Protege URLs et chemins de fichiers (ex: tickets/validation.py)
    placeholders: list[str] = []

    def _mask_path(match: re.Match[str]) -> str:
        placeholders.append(match.group(0))
        return f"__ILIAPATH{len(placeholders) - 1}__"

    protege = _PATH_OR_URL_RE.sub(_mask_path, segment)
    # Supprime les signes diacritiques arabes residuels et kashida
    protege = re.sub(r"[\u064B-\u0652\u0640]", "", protege)
    protege = re.sub(r"\w+", lambda m: plier_mot(m.group(0)), protege)

    for idx, original in enumerate(placeholders):
        protege = protege.replace(f"__ILIAPATH{idx}__", original)
    return protege


def canonicaliser_darija(texte: str) -> str:
    """Canonicalise les variantes darija/arabizi tout en preservant le code Python intact."""
    if not texte:
        return ""
    blocs = texte.split("```")
    for i in range(0, len(blocs), 2):
        parties = _INLINE_CODE_RE.split(blocs[i])
        for j in range(0, len(parties), 2):
            parties[j] = _normaliser_segment_hors_code(parties[j])
        blocs[i] = "".join(parties)
    return "```".join(blocs)


# Alias compatible avec iliacod7_8/seance8_9/client.py
canonicaliser = canonicaliser_darija
