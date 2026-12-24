"""Brique 1 - Point d'entree unique preprocess(texte) conforme a shared/FORMATS.txt."""

from __future__ import annotations

import re

from brique1_nlp.darija_norm import canonicaliser_darija
from brique1_nlp.texte import nettoyer_texte

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_ARABIZI_TOKEN_RE = re.compile(r"[a-zA-Z]*[379][a-zA-Z]+|[a-zA-Z]+[379][a-zA-Z]*")


def estimer_fertilite(texte: str) -> float:
    """Estime la fertilite (tokens par mot) d'un texte multilingue FR/EN/Darija/Code."""
    mots = [m for m in re.split(r"\s+", texte.strip()) if m]
    if not mots:
        return 0.0

    total_tokens_estimes = 0.0
    for mot in mots:
        if _ARABIC_RE.search(mot):
            # En arabe/darija apres extension +399, moyenne ~1.9 tokens/mot
            total_tokens_estimes += max(1.0, len(mot) / 2.6)
        elif _ARABIZI_TOKEN_RE.search(mot):
            # Arabizi apres canonicalisation +399, moyenne ~1.7 tokens/mot
            total_tokens_estimes += max(1.0, len(mot) / 3.1)
        elif "_" in mot or "(" in mot or "." in mot or "/" in mot:
            # Identifiants/code decoupes sur ponctuation et sous-mots
            sous_morceaux = [s for s in re.split(r"[_\W]+", mot) if s]
            total_tokens_estimes += max(1.5, len(sous_morceaux) * 1.15)
        else:
            # Francais / anglais standard BPE Qwen (~1.3-1.6 tokens/mot)
            total_tokens_estimes += max(1.0, len(mot) / 4.2)

    return round(total_tokens_estimes / len(mots), 3)


def preprocess(texte_brut: str) -> dict[str, str | float]:
    """Enchaine nettoyage UTF-8/Unicode/arabe puis canonicalisation darija/arabizi.

    Retourne exactement les cles definies dans shared/FORMATS.txt :
    - texte_propre
    - texte_canonicalise
    - fertilite_estimee
    """
    texte_propre = nettoyer_texte(texte_brut or "")
    texte_canonicalise = canonicaliser_darija(texte_propre)
    fertilite = estimer_fertilite(texte_canonicalise)
    return {
        "texte_propre": texte_propre,
        "texte_canonicalise": texte_canonicalise,
        "fertilite_estimee": fertilite,
    }


if __name__ == "__main__":
    exemples = [
        "Wach had `cloturer_ticket` makhdamsh f tickets/validation.py ???",
        "Erreur d'encodage Ã©tudiant : pourquoi Ã§a plante ?",
        "علاش test_validation ماخدامش؟",
    ]
    for ex in exemples:
        print(ex, "->", preprocess(ex))
