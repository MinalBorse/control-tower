"""
knowledge_base.py
=================
HYBRID RAG over the playbooks AND the suppliers' ESG documents (questionnaires, NGO reports).
Keyword search (BM25) finds exact names like "Bangka"; vector search finds meaning; RRF merges both.
Supplier documents are written by OTHER companies, so they are always treated as untrusted data.
"""

from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from scrt import config
from scrt.data_generator import load
from scrt.llm import get_embeddings


def _chunks() -> list[dict]:
    chunks = []
    for path in sorted((config.DATA_DIR / "docs").glob("*.md")):
        for n, part in enumerate(path.read_text(encoding="utf-8").split("\n## ")[1:]):
            chunks.append({"source_id": f"{path.stem}#{n + 1}", "kind": "playbook", "text": "## " + part.strip()})
    for doc in load("esg_docs").itertuples():
        chunks.append({"source_id": doc.doc_id, "kind": doc.kind, "text": doc.text})
    return chunks


@lru_cache(maxsize=1)
def _index():
    chunks = _chunks()
    return chunks, BM25Okapi([c["text"].lower().split() for c in chunks]), np.array(get_embeddings().embed_documents([c["text"] for c in chunks]))


def search(query: str, k: int = 3, kind: str | None = None) -> list[dict]:
    chunks, bm25, vectors = _index()
    q = np.array(get_embeddings().embed_query(query))
    rankings = [np.argsort(-bm25.get_scores(query.lower().split())),
                np.argsort(-(vectors @ q / (np.linalg.norm(vectors, axis=1) * np.linalg.norm(q) + 1e-9)))]
    fused = {}
    for ranking in rankings:
        for position, index in enumerate(ranking):
            if kind is None or chunks[index]["kind"] == kind:
                fused[index] = fused.get(index, 0) + 1 / (60 + position)
    return [chunks[i] for i in sorted(fused, key=fused.get, reverse=True)[:k]]
