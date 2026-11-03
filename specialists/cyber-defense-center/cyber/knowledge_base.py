"""
knowledge_base.py
=================
RAG over the playbooks (Sprint 2): when an agent investigates, it looks up what OUR company's
playbook says to do, instead of inventing a response.

HYBRID SEARCH (same idea as the other Werk Nord copilots, kept small here):
    keyword search (BM25) finds exact words like "T1486" or "admin share";
    vector search finds meaning ("files locked" ~ "encryption");
    Reciprocal Rank Fusion (RRF) merges both rankings.
Each playbook is split at its "## " headings, so every chunk is one step of one playbook.
"""

from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from cyber import config
from cyber.llm import get_embeddings

PLAYBOOK_DIR = config.DATA_DIR / "playbooks"


def _chunks() -> list[dict]:
    chunks = []
    for path in sorted(PLAYBOOK_DIR.glob("*.md")):
        title = path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        for n, part in enumerate(path.read_text(encoding="utf-8").split("\n## ")[1:]):
            chunks.append({"source_id": f"{path.stem}#{n + 1}", "title": title, "text": "## " + part.strip()})
    return chunks


@lru_cache(maxsize=1)
def _index():
    chunks = _chunks()
    bm25 = BM25Okapi([c["text"].lower().split() for c in chunks])
    vectors = np.array(get_embeddings().embed_documents([c["text"] for c in chunks]))
    return chunks, bm25, vectors


def search(query: str, k: int = 3) -> list[dict]:
    chunks, bm25, vectors = _index()
    keyword_rank = np.argsort(-bm25.get_scores(query.lower().split()))
    q = np.array(get_embeddings().embed_query(query))
    similarity = vectors @ q / (np.linalg.norm(vectors, axis=1) * np.linalg.norm(q) + 1e-9)
    vector_rank = np.argsort(-similarity)
    fused = {}
    for ranking in (keyword_rank, vector_rank):
        for position, index in enumerate(ranking):
            fused[index] = fused.get(index, 0) + 1 / (60 + position)       # RRF with the usual k = 60
    best = sorted(fused, key=fused.get, reverse=True)[:k]
    return [chunks[i] for i in best]
