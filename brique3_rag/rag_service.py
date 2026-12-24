"""Brique 3 - Service RAG hybride avec pre-filtrage ACL strict AVANT classement."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import chromadb

from brique3_rag.index_hybride import (
    CHUNKS_META_FILE,
    COLLECTION_NAME,
    DEFAULT_RRF_K,
    construire_index,
    creer_bm25,
    fusion_rrf,
    obtenir_embedder,
    tokeniser_recherche,
)
from shared.config import ACL_POLICY_PATH, DATA_INDEX_DIR, DEPOT_DIR, ROLES_AUTORISES


def _charger_chunks_autorises(
    role: str,
    index_dir: Path = DATA_INDEX_DIR,
) -> tuple[list[dict[str, Any]], int]:
    """Charge les chunks et applique le PRE-FILTRE ACL avant tout calcul BM25."""
    meta_path = index_dir / CHUNKS_META_FILE
    tous: list[dict[str, Any]] = json.loads(meta_path.read_text(encoding="utf-8"))
    autorises = [c for c in tous if role in c.get("acces", [])]
    nb_exclus = len(tous) - len(autorises)
    return autorises, nb_exclus


def search_rag(
    question: str,
    role: str,
    top_k: int = 3,
    mode: str = "hybride",
    index_dir: Path = DATA_INDEX_DIR,
    depot_dir: Path = DEPOT_DIR,
    acl_path: Path = ACL_POLICY_PATH,
    use_real_embeddings: bool | None = None,
) -> dict[str, Any]:
    """Recherche hybride ChromaDB + BM25 + RRF (k=60) avec pre-filtrage ACL strict.

    Retourne exactement le format shared/FORMATS.txt :
    {
        "passages": [
            {
                "id": "...",
                "source": "tickets/cloture.py",
                "lignes": [12, 31],
                "texte": "...",
                "score_chroma": 0.89,
                "score_bm25": 14.1,
                "score_rrf": 0.0325
            }
        ],
        "passages_filtres_acl": 2
    }
    """
    if role not in ROLES_AUTORISES:
        raise ValueError(f"Role invalide '{role}'. Roles autorises : {ROLES_AUTORISES}")

    if not (index_dir / CHUNKS_META_FILE).is_file() or not (index_dir / "chroma").is_dir():
        construire_index(
            depot_dir=depot_dir,
            acl_path=acl_path,
            index_dir=index_dir,
            use_real_embeddings=use_real_embeddings,
            force=True,
        )

    chunks_autorises, nb_exclus_acl = _charger_chunks_autorises(role, index_dir=index_dir)
    if not chunks_autorises:
        return {"passages": [], "passages_filtres_acl": nb_exclus_acl}

    chunk_par_id = {c["id"]: c for c in chunks_autorises}
    k_candidats = min(max(top_k * 5, 15), len(chunks_autorises))

    # 1. Recherche vectorielle ChromaDB avec pre-filtre ACL natif `where={"acl_<role>": True}`
    classement_chroma: list[tuple[str, float]] = []
    if mode in {"hybride", "chroma"}:
        client = chromadb.PersistentClient(path=str(index_dir / "chroma"))
        collection = client.get_collection(COLLECTION_NAME)
        embedder = obtenir_embedder(use_real_embeddings=use_real_embeddings)
        q_emb = embedder.encode([question])[0]
        res = collection.query(
            query_embeddings=[q_emb],
            n_results=k_candidats,
            where={f"acl_{role}": True},
        )
        ids = res.get("ids", [[]])[0]
        distances = res.get("distances", [[]])[0]
        for doc_id, dist in zip(ids, distances):
            if doc_id in chunk_par_id:
                similarite = max(0.0, 1.0 - float(dist))
                classement_chroma.append((doc_id, similarite))

    # 2. Recherche lexicale BM25 uniquement sur les chunks deja pre-filtres par ACL
    classement_bm25: list[tuple[str, float]] = []
    if mode in {"hybride", "bm25"}:
        corpus_tokens = [tokeniser_recherche(c["texte"] + " " + c["source"]) for c in chunks_autorises]
        bm25 = creer_bm25(corpus_tokens)
        q_tokens = tokeniser_recherche(question)
        scores = bm25.get_scores(q_tokens)
        paires = sorted(
            [(chunks_autorises[i]["id"], float(scores[i])) for i in range(len(chunks_autorises)) if scores[i] > 0],
            key=lambda x: x[1],
            reverse=True,
        )
        classement_bm25 = paires[:k_candidats]

    # 3. Classement final (Chroma seul, BM25 seul, ou Fusion RRF k=60)
    if mode == "chroma":
        fusionnes = [
            {"id": doc_id, "score_chroma": round(sc, 4), "score_bm25": 0.0, "score_rrf": round(sc, 6)}
            for doc_id, sc in classement_chroma[:top_k]
        ]
    elif mode == "bm25":
        fusionnes = [
            {"id": doc_id, "score_chroma": 0.0, "score_bm25": round(sc, 4), "score_rrf": round(sc, 6)}
            for doc_id, sc in classement_bm25[:top_k]
        ]
    else:
        fusionnes = fusion_rrf(classement_chroma, classement_bm25, k=DEFAULT_RRF_K)[:top_k]

    passages: list[dict[str, Any]] = []
    for item in fusionnes:
        fiche = chunk_par_id[item["id"]]
        # Double verrou ACL de securite (defense en profondeur)
        if role not in fiche["acces"]:
            continue
        passages.append(
            {
                "id": fiche["id"],
                "source": fiche["source"],
                "lignes": fiche["lignes"],
                "texte": fiche["texte"],
                "score_chroma": item["score_chroma"],
                "score_bm25": item["score_bm25"],
                "score_rrf": item["score_rrf"],
            }
        )

    return {
        "passages": passages,
        "passages_filtres_acl": nb_exclus_acl,
    }


if __name__ == "__main__":
    print(json.dumps(search_rag("valider_montant_remboursement negatif", role="dev", top_k=3), ensure_ascii=False, indent=2))
