"""
Parses PDFs, chunks text, builds embeddings (sentence-transformers) and a BM25 index.
Run once after generate_docs.py:  python ingest.py

Outputs → data/index/
  chunks.json     — list of {text, source, page}
  embeddings.npy  — float32 matrix, shape (N, D)
  bm25_state.pkl  — serialised BM25Okapi object

Design note — when to upgrade from numpy to a vector DB:
  numpy + brute-force cosine is O(N·D). For this demo (N ~ 50–150 chunks, D = 384)
  it runs in < 5 ms. As a rough rule of thumb, consider a vector DB when:
    • N grows well past ~10 K chunks (exact crossover depends on hardware and query rate)
    • Multiple concurrent users (the DB handles thread safety and connection pooling)
    • You need filtered search (e.g. "only from manual_conductor.pdf")
    • You want persistent incremental updates without re-embedding everything
  Good options: pgvector (if you already run Postgres), Qdrant (self-hosted),
  Weaviate, or Pinecone (managed).
"""
import json
import os
import pickle
from pathlib import Path

import numpy as np

import config

# Heavy imports (pypdf, rank_bm25, sentence_transformers) are deferred to
# ingest() so that retrieval.py can import EMBED_MODEL and _tokenise without
# pulling in PyTorch and other large dependencies at test time.

# ---------------------------------------------------------------------------
# Model — multilingual MiniLM works well for Spanish text,
# is small (< 120 MB) and runs on CPU in < 2 s for this corpus size.
# ---------------------------------------------------------------------------
EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"

CHUNK_SIZE    = 350   # target words per chunk
CHUNK_OVERLAP = 50    # words of overlap to preserve context across boundaries


# ---------------------------------------------------------------------------
# PDF parsing
# ---------------------------------------------------------------------------

def parse_pdf(path: str) -> list[dict]:
    """
    Returns a list of {text, source, page} dicts, one per PDF page.
    'source' is the filename without directory.
    """
    from pypdf import PdfReader  # noqa: PLC0415

    reader = PdfReader(path)
    source = Path(path).name
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = text.strip()
        if text:
            pages.append({"text": text, "source": source, "page": i})
    return pages


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------

def chunk_page(page: dict, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[dict]:
    """
    Splits a page's text into overlapping word-windows.
    Keeps source/page metadata on every chunk so citations work.
    """
    words = page["text"].split()
    if len(words) <= size:
        return [page]   # page fits in one chunk

    chunks = []
    start = 0
    while start < len(words):
        end = min(start + size, len(words))
        chunk_text = " ".join(words[start:end])
        chunks.append({
            "text":   chunk_text,
            "source": page["source"],
            "page":   page["page"],
        })
        start += size - overlap
    return chunks


# ---------------------------------------------------------------------------
# BM25 tokeniser
# ---------------------------------------------------------------------------

def _tokenise(text: str) -> list[str]:
    """
    Lowercase, remove punctuation, split on whitespace.
    Spanish stop-word removal is intentionally skipped so that
    exact terms (plate numbers, article names) stay searchable.
    """
    import re
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return text.split()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def ingest():
    os.makedirs(config.INDEX_DIR, exist_ok=True)

    # 1. Parse all PDFs
    pdf_files = list(Path(config.DOCS_DIR).glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(
            f"No PDFs found in {config.DOCS_DIR}. Run generate_docs.py first."
        )
    print(f"Encontrados {len(pdf_files)} PDFs.")

    all_pages: list[dict] = []
    for pdf in sorted(pdf_files):
        pages = parse_pdf(str(pdf))
        all_pages.extend(pages)
        print(f"  {pdf.name}: {len(pages)} páginas")

    # 2. Chunk
    all_chunks: list[dict] = []
    for page in all_pages:
        all_chunks.extend(chunk_page(page))
    print(f"Total chunks: {len(all_chunks)}")

    # 3. Save chunks metadata
    chunks_path = os.path.join(config.INDEX_DIR, "chunks.json")
    with open(chunks_path, "w", encoding="utf-8") as f:
        json.dump(all_chunks, f, ensure_ascii=False, indent=2)

    # 4. Build BM25 index
    from rank_bm25 import BM25Okapi  # noqa: PLC0415

    print("Construyendo índice BM25...")
    tokenised = [_tokenise(c["text"]) for c in all_chunks]
    bm25 = BM25Okapi(tokenised)
    bm25_path = os.path.join(config.INDEX_DIR, "bm25_state.pkl")
    with open(bm25_path, "wb") as f:
        pickle.dump(bm25, f)

    # 5. Build embedding matrix
    from sentence_transformers import SentenceTransformer  # noqa: PLC0415

    print(f"Cargando modelo de embeddings: {EMBED_MODEL}")
    model = SentenceTransformer(EMBED_MODEL)
    texts = [c["text"] for c in all_chunks]
    print(f"Generando embeddings para {len(texts)} chunks...")
    embeddings = model.encode(texts, batch_size=32, show_progress_bar=True, normalize_embeddings=True)
    # normalize_embeddings=True → cosine similarity reduces to dot product (faster)

    emb_path = os.path.join(config.INDEX_DIR, "embeddings.npy")
    np.save(emb_path, embeddings.astype(np.float32))
    print(f"Embeddings: shape {embeddings.shape}, dtype float32")

    print(f"\nÍndice guardado en {config.INDEX_DIR}/")
    print("  chunks.json")
    print("  bm25_state.pkl")
    print("  embeddings.npy")


if __name__ == "__main__":
    ingest()
