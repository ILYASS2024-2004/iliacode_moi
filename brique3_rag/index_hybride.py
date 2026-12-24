"""Brique 3 - Index hybride ChromaDB (cosinus) + BM25 + fusion RRF (k=60).

Utilise Qwen/Qwen3-Embedding-0.6B si sentence-transformers est installe et active
(ILIACODE_EMBEDDER=qwen ou --real-embeddings), avec repli vectoriel dense deterministe
local (384 dimensions) pour execution instantanee et tests hors-ligne sans erreur.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any

import chromadb
import numpy as np

from brique1_nlp.darija_norm import canonicaliser_darija
from brique1_nlp.texte import nettoyer_texte
from brique3_rag.chunker import decouper_depot, detecter_fichiers_modifies
from shared.config import (
    ACL_POLICY_PATH,
    DATA_INDEX_DIR,
    DEPOT_DIR,
    EMBEDDING_MODEL_NAME,
    ROLES_AUTORISES,
)

COLLECTION_NAME = "iliacode_depot"
HASH_CACHE_FILE = "hashes_sha256.json"
CHUNKS_META_FILE = "chunks_metadata.json"
DEFAULT_RRF_K = 60

_WORD_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)


def tokeniser_recherche(texte: str) -> list[str]:
    """Tokenise un texte multilingue (FR/EN/Darija/Code) pour BM25 et embeddings locaux."""
    propre = canonicaliser_darija(nettoyer_texte(texte)).lower()
    mots = _WORD_RE.findall(propre)
    etendus: list[str] = []
    for m in mots:
        etendus.append(m)
        if "_" in m:
            for part in m.split("_"):
                if len(part) >= 2:
                    etendus.append(part)
    return etendus


class LocalHashEmbedder:
    """Embedder dense 384-d deterministe (mots + trigrammes) L2-normalise pour execution rapide CPU."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim
        self.name = "local-hashed-dense-384"

    def encode(self, textes: list[str]) -> list[list[float]]:
        vecteurs: list[list[float]] = []
        for texte in textes:
            vec = np.zeros(self.dim, dtype=np.float32)
            tokens = tokeniser_recherche(texte)
            counts = Counter(tokens)
            for tok, freq in counts.items():
                poids = 1.0 + math.log(1.0 + freq)
                digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dim
                signe = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += signe * poids * 2.0
                # Trigrammes de caracteres pour la robustesse morphologique/darija
                if len(tok) >= 4:
                    padded = f"^{tok}$"
                    for i in range(len(padded) - 2):
                        tri = padded[i : i + 3]
                        td = hashlib.blake2b(tri.encode("utf-8"), digest_size=8).digest()
                        tidx = int.from_bytes(td[:4], "little") % self.dim
                        tsign = 1.0 if (td[4] & 1) == 0 else -1.0
                        vec[tidx] += tsign * 0.45
            norme = float(np.linalg.norm(vec))
            if norme > 1e-9:
                vec /= norme
            vecteurs.append(vec.tolist())
        return vecteurs


class QwenSentenceEmbedder:
    """Wrapper autour de Qwen/Qwen3-Embedding-0.6B via sentence-transformers (auto GPU/CPU anti-OOM)."""

    def __init__(self, model_name: str = EMBEDDING_MODEL_NAME) -> None:
        from sentence_transformers import SentenceTransformer  # type: ignore

        device = "cpu"
        try:
            import torch

            if torch.cuda.is_available():
                free_bytes, _ = torch.cuda.mem_get_info()
                # Utilise CUDA uniquement s'il reste >= 2.5 Go libres (evite OOM quand vLLM tourne)
                if free_bytes >= 2.5 * (1024**3):
                    device = "cuda"
        except Exception:
            device = "cpu"

        self.name = model_name
        self.device = device
        print(f"[RAG] Chargement {model_name} sur {device}...")
        self.model = SentenceTransformer(model_name, device=device, trust_remote_code=False)

    def encode(self, textes: list[str]) -> list[list[float]]:
        embs = self.model.encode(textes, normalize_embeddings=True, show_progress_bar=False)
        return embs.tolist()


_EMBEDDER_CACHE: dict[str, Any] = {}


def obtenir_embedder(use_real_embeddings: bool | None = None) -> Any:
    """Retourne l'embedder actif (Qwen3-Embedding-0.6B si demande/disponible, sinon LocalHashEmbedder)."""
    if use_real_embeddings is None:
        use_real_embeddings = os.getenv("ILIACODE_EMBEDDER", "auto").strip().lower() in {"qwen", "real", "true"}
    key = "qwen" if use_real_embeddings else "local"
    if key in _EMBEDDER_CACHE:
        return _EMBEDDER_CACHE[key]
    if use_real_embeddings:
        try:
            emb = QwenSentenceEmbedder(EMBEDDING_MODEL_NAME)
            _EMBEDDER_CACHE[key] = emb
            return emb
        except Exception:
            pass
    emb = LocalHashEmbedder(dim=384)
    _EMBEDDER_CACHE[key] = emb
    return emb


class BM25PurePython:
    """Implementation exacte d'Okapi BM25 (compatible avec rank_bm25 si absent)."""

    def __init__(self, corpus_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.n_docs = len(corpus_tokens)
        self.doc_lens = [len(d) for d in corpus_tokens]
        self.avgdl = (sum(self.doc_lens) / self.n_docs) if self.n_docs else 1.0
        self.tfs = [Counter(d) for d in corpus_tokens]
        df: Counter[str] = Counter()
        for tf in self.tfs:
            for terme in tf:
                df[terme] += 1
        self.idf = {
            terme: math.log(1.0 + (self.n_docs - freq + 0.5) / (freq + 0.5))
            for terme, freq in df.items()
        }

    def get_scores(self, query_tokens: list[str]) -> list[float]:
        scores = [0.0] * self.n_docs
        for q in query_tokens:
            idf = self.idf.get(q)
            if idf is None:
                continue
            for idx, tf_map in enumerate(self.tfs):
                tf = tf_map.get(q, 0)
                if tf == 0:
                    continue
                dl = self.doc_lens[idx]
                denom = tf + self.k1 * (1.0 - self.b + self.b * dl / self.avgdl)
                scores[idx] += idf * (tf * (self.k1 + 1.0)) / max(1e-9, denom)
        return scores


def creer_bm25(corpus_tokens: list[list[str]]) -> Any:
    """Utilise rank_bm25.BM25Okapi s'il est installe, sinon BM25PurePython."""
    try:
        from rank_bm25 import BM25Okapi  # type: ignore

        return BM25Okapi(corpus_tokens)
    except ImportError:
        return BM25PurePython(corpus_tokens)


def fusion_rrf(
    classement_chroma: list[tuple[str, float]],
    classement_bm25: list[tuple[str, float]],
    k: int = DEFAULT_RRF_K,
) -> list[dict[str, Any]]:
    """Fusion Reciprocal Rank Fusion (RRF, k=60) de ChromaDB et BM25."""
    scores_chroma = {doc_id: score for doc_id, score in classement_chroma}
    scores_bm25 = {doc_id: score for doc_id, score in classement_bm25}
    rrf: dict[str, float] = {}

    for rang, (doc_id, _) in enumerate(classement_chroma, start=1):
        rrf[doc_id] = rrf.get(doc_id, 0.0) + 1.0 / (k + rang)
    for rang, (doc_id, _) in enumerate(classement_bm25, start=1):
        rrf[doc_id] = rrf.get(doc_id, 0.0) + 1.0 / (k + rang)

    ordonnes = sorted(rrf.items(), key=lambda x: x[1], reverse=True)
    return [
        {
            "id": doc_id,
            "score_chroma": round(float(scores_chroma.get(doc_id, 0.0)), 4),
            "score_bm25": round(float(scores_bm25.get(doc_id, 0.0)), 4),
            "score_rrf": round(float(score_rrf), 6),
        }
        for doc_id, score_rrf in ordonnes
    ]


def construire_index(
    depot_dir: Path = DEPOT_DIR,
    acl_path: Path = ACL_POLICY_PATH,
    index_dir: Path = DATA_INDEX_DIR,
    use_real_embeddings: bool | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Construit (ou met a jour de maniere incrementale via SHA-256) ChromaDB + BM25."""
    index_dir.mkdir(parents=True, exist_ok=True)
    hash_path = index_dir / HASH_CACHE_FILE
    meta_path = index_dir / CHUNKS_META_FILE
    chroma_dir = index_dir / "chroma"

    anciens_hashes = json.loads(hash_path.read_text(encoding="utf-8")) if hash_path.is_file() else {}
    modifies, nouveaux_hashes = detecter_fichiers_modifies(depot_dir, anciens_hashes)

    if not force and not modifies and meta_path.is_file() and chroma_dir.is_dir():
        existants = json.loads(meta_path.read_text(encoding="utf-8"))
        return {
            "status": "up_to_date",
            "nb_chunks": len(existants),
            "fichiers_modifies": 0,
            "index_dir": str(index_dir),
        }

    chunks = decouper_depot(depot_dir=depot_dir, acl_path=acl_path)
    embedder = obtenir_embedder(use_real_embeddings=use_real_embeddings)

    client = chromadb.PersistentClient(path=str(chroma_dir))
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine", "embedder": embedder.name},
    )

    # Insertion par lots dans ChromaDB avec drapeaux booleens ACL (pre-filtrage natif !)
    batch_size = 128
    for i in range(0, len(chunks), batch_size):
        lot = chunks[i : i + batch_size]
        textes = [c["texte"] for c in lot]
        embeddings = embedder.encode(textes)
        metadatas = []
        for c in lot:
            meta: dict[str, Any] = {
                "source": c["source"],
                "ligne_debut": int(c["lignes"][0]),
                "ligne_fin": int(c["lignes"][1]),
                "hash": c["hash"],
                "acces_csv": ",".join(c["acces"]),
            }
            for role in ROLES_AUTORISES:
                meta[f"acl_{role}"] = role in c["acces"]
            metadatas.append(meta)

        collection.add(
            ids=[c["id"] for c in lot],
            documents=textes,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    meta_path.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
    hash_path.write_text(json.dumps(nouveaux_hashes, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "status": "rebuilt",
        "nb_chunks": len(chunks),
        "fichiers_modifies": len(modifies),
        "embedder": embedder.name,
        "index_dir": str(index_dir),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Construit l'index hybride ChromaDB + BM25 d'ILIACode")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--real-embeddings", action="store_true", help="Utilise Qwen/Qwen3-Embedding-0.6B")
    args = parser.parse_args()
    res = construire_index(use_real_embeddings=args.real_embeddings, force=args.force)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
