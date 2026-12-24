"""Tests unitaires Brique 3 - chunker.py (<= 450 tokens, lignes reelles, SHA-256, ACL)."""

from __future__ import annotations

from pathlib import Path

from brique3_rag.chunker import decouper_depot, detecter_fichiers_modifies
from shared.config import ACL_POLICY_PATH, CHUNK_MAX_TOKENS, DEPOT_DIR


def test_decouper_depot_respecte_taille_max_et_metadonnees() -> None:
    chunks = decouper_depot(DEPOT_DIR, ACL_POLICY_PATH)
    assert len(chunks) > 100
    cles_attendues = {"id", "source", "lignes", "acces", "hash", "nb_tokens", "texte"}
    for c in chunks:
        assert cles_attendues.issubset(c.keys())
        assert c["nb_tokens"] <= CHUNK_MAX_TOKENS + 25  # petite marge pour en-tetes de tableau
        assert len(c["lignes"]) == 2
        assert 1 <= c["lignes"][0] <= c["lignes"][1]
        assert len(c["hash"]) == 64


def test_acl_strict_sur_deploiement() -> None:
    chunks = decouper_depot(DEPOT_DIR, ACL_POLICY_PATH)
    deploiement_chunks = [c for c in chunks if c["source"].startswith("deploiement/")]
    assert len(deploiement_chunks) > 0
    for c in deploiement_chunks:
        assert c["acces"] == ["admin"]


def test_detection_hash_incremental(tmp_path: Path) -> None:
    f = tmp_path / "module.py"
    f.write_text("def a():\n    return 1\n", encoding="utf-8")
    mod1, hashes1 = detecter_fichiers_modifies(tmp_path, {})
    assert len(mod1) == 1

    mod2, hashes2 = detecter_fichiers_modifies(tmp_path, hashes1)
    assert mod2 == []
    assert hashes2 == hashes1

    f.write_text("def a():\n    return 2\n", encoding="utf-8")
    mod3, _ = detecter_fichiers_modifies(tmp_path, hashes2)
    assert len(mod3) == 1
