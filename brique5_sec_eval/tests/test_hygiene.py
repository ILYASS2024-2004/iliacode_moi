"""Tests unitaires Brique 5 - hygiene.py (masquage des cles API, tokens et mots de passe)."""

from __future__ import annotations

from brique5_sec_eval.hygiene import JETON_MASQUE, masquer_secrets


def test_masquer_secrets_api_keys_et_tokens() -> None:
    brut = (
        "CLE_ILIACODE=super-secret-2026 "
        "OPENAI=sk-proj-1234567890abcdefghij "
        "HF=hf_AbCdEfGhIjKlMnOpQrStUv "
        "GH=ghp_1234567890abcdefghij123456 "
        "Authorization: Bearer abcdef1234567890xyz"
    )
    propre, nb = masquer_secrets(brut)
    assert nb >= 5
    assert "super-secret-2026" not in propre
    assert "sk-proj-1234567890" not in propre
    assert "hf_AbCdEfGhIjKlMnOpQrStUv" not in propre
    assert "ghp_1234567890" not in propre
    assert "abcdef1234567890xyz" not in propre
    assert JETON_MASQUE in propre


def test_masquer_secrets_preserve_texte_sain() -> None:
    sain = "Explique moi la fonction cloturer_ticket dans tickets/cloture.py."
    propre, nb = masquer_secrets(sain)
    assert propre == sain
    assert nb == 0
