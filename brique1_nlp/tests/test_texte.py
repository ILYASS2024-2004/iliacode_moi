"""Tests unitaires Brique 1 - texte.py (UTF-8, mojibake, normalisation Unicode/arabe)."""

from __future__ import annotations

from pathlib import Path

from brique1_nlp.texte import lire_utf8, nettoyer_texte, normaliser_unicode_arabe, reparer_mojibake


def test_lire_utf8_standard_et_bom(tmp_path: Path) -> None:
    f_utf8 = tmp_path / "doc.txt"
    f_utf8.write_text("Équipe ILIACode — الدارجة المغربية", encoding="utf-8")
    assert "Équipe" in lire_utf8(f_utf8)
    assert "الدارجة" in lire_utf8(f_utf8)

    f_bom = tmp_path / "bom.txt"
    f_bom.write_bytes("Bonjour été".encode("utf-8-sig"))
    assert lire_utf8(f_bom) == "Bonjour été"


def test_reparer_mojibake_francais() -> None:
    casse = "CrÃ©ation d'un ticket d'Ã©tudiant Ã  FÃ¨s"
    repare = reparer_mojibake(casse)
    assert "Création" in repare
    assert "étudiant" in repare
    assert "Fès" in repare


def test_normaliser_unicode_arabe_supprime_tashkeel_et_unifie_alef() -> None:
    brut = "أَخْطَاءُ إِدْخَالٍ فِي الكُودِ ـ إلخ"
    propre = normaliser_unicode_arabe(brut)
    assert "أ" not in propre
    assert "إ" not in propre
    assert "ـ" not in propre
    assert "\u064e" not in propre  # fatha supprimee
    assert "اخطاء" in propre
    assert "ادخال" in propre


def test_normaliser_unicode_arabe_preserve_blocs_code() -> None:
    texte = "أَصْلِحْ هذا:\n```python\ndef verifier_données():\n    return 'أَ'\n```"
    propre = normaliser_unicode_arabe(texte)
    assert "اصلح" in propre
    assert "return 'أَ'" in propre


def test_nettoyer_texte_complet() -> None:
    resultat = nettoyer_texte("  DÃ©ploiement   إِنتَاج  ")
    assert resultat == "Déploiement انتاج"
