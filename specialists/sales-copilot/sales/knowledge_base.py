"""
knowledge_base.py
=================
RAG over two kinds of text (Sprint 2, Parts 2 and 3):

    policy   data/docs/*.md (discount policy, commentary guideline, forecasting guideline, budget assumptions)
    note     crm_notes.csv (what sales people wrote about customers and reps)

CRM notes use everyday words ("moved volume to a competitor"), so we combine KEYWORD
search (BM25, great for names like "Fischer" or "P-G") with VECTOR search (meaning)
= HYBRID search, merged by Reciprocal Rank Fusion.

METADATA FILTERS: each note knows its partner (customer or rep) and month, so the
agent can search "only Fischer, October" (better context precision).
"""

import re

import chromadb
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

from sales import config
from sales.data_generator import load
from sales.llm import embeddings_name, get_embeddings

RRF_K = 60


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9\-]+", text.lower())


class KnowledgeBase:
    def __init__(self):
        self.chunks: list[Document] = []
        self.bm25 = None
        self.collection = None
        self.embeddings = get_embeddings()

    def build(self) -> None:
        """Load -> split -> embed -> store (embedding only when the collection is out of date)."""
        self.chunks = self._load_documents() + self._load_notes()
        self.bm25 = BM25Okapi([_tokenize(c.page_content) for c in self.chunks])
        client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        name = "sales-" + re.sub(r"[^a-zA-Z0-9]", "-", embeddings_name()).strip("-")
        self.collection = client.get_or_create_collection(name=name, embedding_function=None,
                                                          metadata={"hnsw:space": "cosine"})
        if self.collection.count() != len(self.chunks):
            old = self.collection.get()["ids"]
            if old:
                self.collection.delete(ids=old)
            texts = [c.page_content for c in self.chunks]
            self.collection.add(ids=[c.metadata["source_id"] for c in self.chunks], documents=texts,
                                embeddings=self.embeddings.embed_documents(texts),
                                metadatas=[c.metadata for c in self.chunks])

    def _load_documents(self) -> list[Document]:
        """Split by headings first (one topic per chunk), then by size with overlap."""
        by_heading = MarkdownHeaderTextSplitter([("#", "doc"), ("##", "section")], strip_headers=False)
        by_size = RecursiveCharacterTextSplitter(chunk_size=config.CHUNK_SIZE, chunk_overlap=config.CHUNK_OVERLAP)
        chunks = []
        for path in sorted(config.DOCS_DIR.glob("*.md")):
            kind = "policy"
            for number, piece in enumerate(by_size.split_documents(by_heading.split_text(path.read_text(encoding="utf-8")))):
                title, section = piece.metadata.get("doc", path.stem), piece.metadata.get("section", "")
                piece.page_content = f"[{title} | {section}]\n{piece.page_content}"
                piece.metadata = {"source_id": f"{path.stem}#{number}", "kind": kind, "section": section,
                                  "partner": "", "month": 0}
                chunks.append(piece)
        return chunks

    def _load_notes(self) -> list[Document]:
        """One chunk per note (they are short)."""
        chunks = []
        for row in load("crm_notes").itertuples():
            text = f"[CRM note about {row.partner}, month {config.MONTH_NAMES[row.month - 1]}]\n{row.text}"
            chunks.append(Document(page_content=text, metadata={
                "source_id": row.note_id, "kind": "note", "section": f"{row.partner} {config.MONTH_NAMES[row.month - 1]}",
                "partner": row.partner, "month": int(row.month)}))
        return chunks

    # --- search -------------------------------------------------------------
    def _keyword(self, query, k):
        scores = self.bm25.get_scores(_tokenize(query))
        ranked = sorted(zip(self.chunks, scores), key=lambda p: p[1], reverse=True)
        return [(d, float(s)) for d, s in ranked[:k] if s > 0]

    def _vector(self, query, k):
        result = self.collection.query(query_embeddings=[self.embeddings.embed_query(query)],
                                       n_results=min(k, len(self.chunks)))
        by_id = {c.metadata["source_id"]: c for c in self.chunks}
        return [(by_id[i], 1.0 - float(d)) for i, d in zip(result["ids"][0], result["distances"][0])]

    def _hybrid(self, query, k):
        fused, by_id = {}, {}
        for results in (self._keyword(query, k), self._vector(query, k)):
            for rank, (doc, _) in enumerate(results, start=1):
                sid = doc.metadata["source_id"]
                by_id[sid] = doc
                fused[sid] = fused.get(sid, 0.0) + 1.0 / (RRF_K + rank)
        return [(by_id[s], score) for s, score in sorted(fused.items(), key=lambda p: -p[1])[:k]]

    def search(self, query: str, k: int = config.TOP_K, mode: str = "hybrid", kind: str = "all",
               partner: str | None = None, month: int | None = None) -> list[dict]:
        """kind = all | policy | note.  partner/month filter the CRM notes."""
        hits = {"keyword": self._keyword, "vector": self._vector}.get(mode, self._hybrid)(query, max(k * 6, 40))

        def keep(doc) -> bool:
            meta = doc.metadata
            if kind != "all" and meta["kind"] != kind:
                return False
            if partner and meta["kind"] == "note" and meta["partner"] != partner:
                return False
            if month and meta["kind"] == "note" and meta["month"] != int(month):
                return False
            return True

        return [{"source_id": d.metadata["source_id"], "kind": d.metadata["kind"], "section": d.metadata["section"],
                 "text": d.page_content, "score": round(s, 4)} for d, s in hits if keep(d)][:k]


_KB: KnowledgeBase | None = None


def get_knowledge_base() -> KnowledgeBase:
    global _KB
    if _KB is None:
        _KB = KnowledgeBase()
        _KB.build()
    return _KB


def format_hits_for_llm(hits: list[dict]) -> str:
    if not hits:
        return "No matching documents found."
    return "\n\n".join(f'<source id="{h["source_id"]}">\n{h["text"]}\n</source>' for h in hits)
