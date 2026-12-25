"""Brique 1 - Nettoyage UTF-8, reparation mojibake et normalisation Unicode/arabe."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

try:
    import ftfy  # type: ignore
except ImportError:  # pragma: no cover
    ftfy = None

# Marqueurs typiques d'un texte UTF-8 decode par erreur en Latin-1 / Windows-1252
_MOJIBAKE_RE = re.compile(r"(?:Ã[\x80-\xbf ]|Â[\x80-\xbf]|â[\x80-\xbf]{2}|Ø[\x80-\xbf]|Ù[\x80-\xbf])")
_LATIN_RUN_RE = re.compile(r"[\x00-\xff]+")

_MOJIBAKE_MAP = {
    "Ã ": "à",
    "Ã©": "é",
    "Ã¨": "è",
    "Ãª": "ê",
    "Ã«": "ë",
    "Ã¢": "â",
    "Ã¤": "ä",
    "Ã®": "î",
    "Ã¯": "ï",
    "Ã´": "ô",
    "Ã¶": "ö",
    "Ã¹": "ù",
    "Ã»": "û",
    "Ã¼": "ü",
    "Ã§": "ç",
    "Ã‰": "É",
    "Ãˆ": "È",
    "Ã€": "À",
    "â€™": "'",
    "â€œ": '"',
    "â€": '"',
    "â€“": "-",
    "â€”": "—",
}

# Diacritiques arabes (harakat / tashkeel) et tatweel (kashida)
_ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")

_ARABIC_CHAR_MAP = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ؤ": "و",
        "ئ": "ي",
        "ة": "ه",
    }
)


def lire_utf8(chemin: str | Path) -> str:
    """Lit un fichier texte en UTF-8 (avec gestion BOM et repli Windows-1252/Latin-1)."""
    path = Path(chemin)
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def reparer_mojibake(texte: str) -> str:
    """Repare les sequences UTF-8 cassees (ex: 'Ã©' -> 'é', 'Ã ' -> 'à', arabe casse)."""
    if not texte:
        return ""
    resultat = texte
    if ftfy is not None:
        resultat = ftfy.fix_text(resultat)

    # Repli deterministe segment par segment (fonctionne meme sur texte mixte FR + Arabe sans ftfy)
    if _MOJIBAKE_RE.search(resultat):
        def _fix_latin_run(match: re.Match[str]) -> str:
            seg = match.group(0)
            if not _MOJIBAKE_RE.search(seg):
                return seg
            for enc in ("latin-1", "cp1252"):
                try:
                    candidat = seg.encode(enc).decode("utf-8")
                    if not _MOJIBAKE_RE.search(candidat):
                        return candidat
                except (UnicodeEncodeError, UnicodeDecodeError):
                    continue
            for mauvais, bon in _MOJIBAKE_MAP.items():
                seg = seg.replace(mauvais, bon)
            return seg

        resultat = _LATIN_RUN_RE.sub(_fix_latin_run, resultat)
        if _MOJIBAKE_RE.search(resultat):
            for mauvais, bon in _MOJIBAKE_MAP.items():
                resultat = resultat.replace(mauvais, bon)

    # Suppression des caracteres invisibles problematiques (zero-width, BOM residuel)
    resultat = resultat.replace("\ufeff", "").replace("\u200b", "").replace("\r\n", "\n").replace("\r", "\n")
    return resultat


def normaliser_unicode_arabe(texte: str, unifier_taa_marbuta: bool = False) -> str:
    """Applique NFKC, supprime tashkeel/tatweel et unifie les variantes de lettres arabes.

    Les blocs de code entoures de ``` restent intacts.
    """
    if not texte:
        return ""

    morceaux = texte.split("```")
    table = dict(_ARABIC_CHAR_MAP)
    if not unifier_taa_marbuta:
        table.pop(ord("ة"), None)

    for i in range(0, len(morceaux), 2):
        seg = unicodedata.normalize("NFKC", morceaux[i])
        seg = _ARABIC_DIACRITICS_RE.sub("", seg)
        seg = seg.translate(table)
        # Normalise les espaces multiples horizontaux sans casser les sauts de ligne
        seg = re.sub(r"[ \t]{2,}", " ", seg)
        morceaux[i] = seg
    return "```".join(morceaux)


def nettoyer_texte(texte: str) -> str:
    """Enchaine reparation mojibake puis normalisation Unicode/arabe."""
    return normaliser_unicode_arabe(reparer_mojibake(texte)).strip()
