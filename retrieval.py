"""
Hybrid retrieval: BM25 (lexical) + semantic embeddings, fused with RRF.

Why hybrid?
  • BM25 excels at exact matches: plate numbers (ABC123), article numbers,
    Spanish technical terms the embedding model may have split differently.
  • Semantic search handles paraphrases and concept queries even when the
    exact words differ.
  • Reciprocal Rank Fusion (RRF) combines both lists without needing to
    normalise incompatible score scales — it uses only the rank positions.

RRF formula:  score(d) = Σ  1 / (k + rank_i(d))
  k = 60 is the standard constant from Cormack et al. 2009.
  Ties are broken by the order of the BM25 list.
"""
import json
import pickle
from functools import lru_cache
from pathlib import Path

import numpy as np

import config
from ingest import EMBED_MODEL, _tokenise

RRF_K = 60


# ---------------------------------------------------------------------------
# Lazy-load index assets (cached after first call)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _load_index():
    idx_dir = Path(config.INDEX_DIR)

    with open(idx_dir / "chunks.json", encoding="utf-8") as f:
        chunks = json.load(f)

    with open(idx_dir / "bm25_state.pkl", "rb") as f:
        bm25 = pickle.load(f)

    embeddings = np.load(idx_dir / "embeddings.npy")   # shape (N, D), float32

    # Lazy import: sentence_transformers pulls in PyTorch (~1 GB).
    # Keeping it inside the cached loader means importing retrieval.py in tests
    # (without sentence_transformers installed) doesn't fail at import time.
    from sentence_transformers import SentenceTransformer  # noqa: PLC0415

    model = SentenceTransformer(EMBED_MODEL)

    return chunks, bm25, embeddings, model


# ---------------------------------------------------------------------------
# Individual retrievers
# ---------------------------------------------------------------------------

def _bm25_search(query: str, k: int) -> list[int]:
    """Returns chunk indices sorted by BM25 score (best first)."""
    chunks, bm25, _, _ = _load_index()
    scores = bm25.get_scores(_tokenise(query))
    # argsort ascending, then reverse for descending
    ranked = np.argsort(scores)[::-1]
    return ranked[:k].tolist()


def _semantic_search(query: str, k: int) -> list[int]:
    """Returns chunk indices sorted by cosine similarity (best first)."""
    chunks, _, embeddings, model = _load_index()
    q_emb = model.encode([query], normalize_embeddings=True)[0]  # shape (D,)
    sims  = embeddings @ q_emb                                   # dot product = cosine (normalised)
    ranked = np.argsort(sims)[::-1]
    return ranked[:k].tolist()


# ---------------------------------------------------------------------------
# Reciprocal Rank Fusion
# ---------------------------------------------------------------------------

def _rrf(lists: list[list[int]], k: int = RRF_K) -> list[int]:
    """
    Merges ranked lists using RRF.
    Returns chunk indices sorted by fused score (best first).
    """
    scores: dict[int, float] = {}
    for ranked in lists:
        for rank, idx in enumerate(ranked, start=1):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.__getitem__, reverse=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def hybrid_search(query: str) -> list[dict]:
    """
    Returns the top-N most relevant chunks as dicts with keys:
      text, source, page, rank (1-based position in final list)

    Retrieval steps:
      1. BM25 top-K
      2. Semantic top-K
      3. RRF fusion
      4. Return top-N (config.TOP_N_FINAL)
    """
    bm25_idxs     = _bm25_search(query,    config.TOP_K_BM25)
    semantic_idxs = _semantic_search(query, config.TOP_K_SEMANTIC)
    merged_idxs   = _rrf([bm25_idxs, semantic_idxs])

    chunks = _load_index()[0]
    results = []
    for rank, idx in enumerate(merged_idxs[:config.TOP_N_FINAL], start=1):
        chunk = dict(chunks[idx])
        chunk["rank"] = rank
        results.append(chunk)
    return results


def format_context(chunks: list[dict]) -> str:
    """
    Formats retrieved chunks into a system-prompt-friendly string.
    Each chunk is labelled with its source and page so the LLM can cite them.
    """
    if not chunks:
        return ""
    parts = ["### Contexto de documentos internos\n"]
    for c in chunks:
        parts.append(
            f"[Fuente: {c['source']}, página {c['page']}]\n{c['text']}\n"
        )
    return "\n".join(parts)
