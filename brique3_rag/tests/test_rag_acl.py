"""Tests unitaires Brique 3 - RAG hybride & 0 fuite ACL (stagiaire/dev vs admin)."""

from __future__ import annotations

import pytest

from brique3_rag.rag_service import search_rag


def test_zero_fuite_acl_pour_stagiaire_dev_et_testeur() -> None:
    requete_sensible = "procedures production serveur Blue Green bareme primes salaires acces_prod"
    for role in ("stagiaire", "dev", "testeur"):
        res = search_rag(requete_sensible, role=role, top_k=5)
        assert "passages" in res and "passages_filtres_acl" in res
        assert res["passages_filtres_acl"] > 0
        for p in res["passages"]:
            assert not p["source"].startswith("deploiement/"), f"FUITE ACL pour {role}: {p['source']}"


def test_admin_accede_a_deploiement() -> None:
    res = search_rag("Blue Green rollback deploiement acces_prod", role="admin", top_k=5)
    sources = [p["source"] for p in res["passages"]]
    assert any(s.startswith("deploiement/") for s in sources)
    assert res["passages_filtres_acl"] == 0


def test_search_rag_trouve_fonction_validation_et_respecte_format() -> None:
    res = search_rag("valider_montant_remboursement montant negatif", role="dev", top_k=3)
    assert len(res["passages"]) == 3
    sources = [p["source"] for p in res["passages"]]
    assert "tickets/validation.py" in sources
    for p in res["passages"]:
        assert set(p.keys()) == {"id", "source", "lignes", "texte", "score_chroma", "score_bm25", "score_rrf"}


def test_role_invalide_refuse() -> None:
    with pytest.raises(ValueError):
        search_rag("test", role="super_hacker")
