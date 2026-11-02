"""
knowledge_base.py
=================
RAG over two kinds of text (Course: Sprint 2, Parts 2 and 3):

1. PROCEDURES  (data/docs/*.md)   -> KPI rules, SOPs, corrective actions
2. SHIFT REPORTS (shift_reports.csv) -> what people wrote each day, in their own words

Shift reports never contain cause codes. A report says "the spindle seized",
not "breakdown". That is exactly why we need MEANING search (vectors) next to
KEYWORD search (BM25): hybrid search finds both "M-05" and "machine stopped".

Metadata filters: every shift report chunk knows its line, week and weekday,
so the agent can search "only Line 2, week 2" (better context precision).
"""

import re

import chromadb
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

from adherence import config
from adherence.data_generator import load
from adherence.llm import embeddings_name, get_embeddings

RRF_K = 60  # Reciprocal Rank Fusion constant


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9\-]+", text.lower())


class KnowledgeBase:
    def __init__(self):
        self.chunks: list[Document] = []
        self.bm25 = None
        self.collection = None
        self.embeddings = get_embeddings()

    # ------------------------------------------------------------------
    # Build: load -> split -> embed -> store
    # ------------------------------------------------------------------
    def build(self) -> None:
        self.chunks = self._load_procedures() + self._load_shift_reports()
        self.bm25 = BM25Okapi([_tokenize(c.page_content) for c in self.chunks])

        client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        name = "plant-" + re.sub(r"[^a-zA-Z0-9]", "-", embeddings_name()).strip("-")
        self.collection = client.get_or_create_collection(name=name, embedding_function=None,
                                                          metadata={"hnsw:space": "cosine"})
        if self.collection.count() != len(self.chunks):       # only embed when needed (saves cost)
            old_ids = self.collection.get()["ids"]
            if old_ids:
                self.collection.delete(ids=old_ids)
            texts = [c.page_content for c in self.chunks]
            self.collection.add(
                ids=[c.metadata["source_id"] for c in self.chunks],
                documents=texts,
                embeddings=self.embeddings.embed_documents(texts),
                metadatas=[c.metadata for c in self.chunks],
            )

    def _load_procedures(self) -> list[Document]:
        """Split each markdown document by headings, then by size (with overlap)."""
        header_splitter = MarkdownHeaderTextSplitter([("#", "doc"), ("##", "section")], strip_headers=False)
        size_splitter = RecursiveCharacterTextSplitter(chunk_size=config.CHUNK_SIZE, chunk_overlap=config.CHUNK_OVERLAP)
        chunks = []
        for path in sorted(config.DOCS_DIR.glob("*.md")):
            pieces = size_splitter.split_documents(header_splitter.split_text(path.read_text(encoding="utf-8")))
            for number, piece in enumerate(pieces):
                title, section = piece.metadata.get("doc", path.stem), piece.metadata.get("section", "")
                piece.page_content = f"[{title} | {section}]\n{piece.page_content}"
                piece.metadata = {"source_id": f"{path.stem}#{number}", "kind": "procedure",
                                  "title": title, "section": section, "line": "", "week": 0, "weekday": ""}
                chunks.append(piece)
        return chunks

    def _load_shift_reports(self) -> list[Document]:
        """One chunk per shift report. They are short, so no splitting needed."""
        chunks = []
        for row in load("shift_reports").itertuples():
            source_id = f"report-W{row.week}-{row.line}-{row.weekday}"
            text = f"[Shift report {row.line}, week {row.week}, {row.weekday} {row.date}]\n{row.report}"
            chunks.append(Document(page_content=text, metadata={
                "source_id": source_id, "kind": "shift_report", "title": "Shift report",
                "section": f"{row.line} W{row.week} {row.weekday}",
                "line": row.line, "week": int(row.week), "weekday": row.weekday,
            }))
        return chunks

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def _keyword(self, query: str, k: int):
        scores = self.bm25.get_scores(_tokenize(query))
        ranked = sorted(zip(self.chunks, scores), key=lambda p: p[1], reverse=True)
        return [(d, float(s)) for d, s in ranked[:k] if s > 0]

    def _vector(self, query: str, k: int):
        result = self.collection.query(query_embeddings=[self.embeddings.embed_query(query)],
                                       n_results=min(k, len(self.chunks)))
        by_id = {c.metadata["source_id"]: c for c in self.chunks}
        return [(by_id[i], 1.0 - float(d)) for i, d in zip(result["ids"][0], result["distances"][0])]

    def _hybrid(self, query: str, k: int):
        fused, by_id = {}, {}
        for results in (self._keyword(query, k), self._vector(query, k)):
            for rank, (doc, _) in enumerate(results, start=1):
                sid = doc.metadata["source_id"]
                by_id[sid] = doc
                fused[sid] = fused.get(sid, 0.0) + 1.0 / (RRF_K + rank)
        best = sorted(fused.items(), key=lambda p: p[1], reverse=True)
        return [(by_id[s], score) for s, score in best[:k]]

    def search(self, query: str, k: int = config.TOP_K, mode: str = "hybrid", kind: str = "all",
               line: str | None = None, week: int | None = None) -> list[dict]:
        """
        kind = "all" | "procedure" | "shift_report"
        line / week = optional METADATA FILTERS for shift reports.
        We search deeper first, then filter, then keep the top k.
        """
        deep = max(k * 6, 30)
        hits = {"keyword": self._keyword, "vector": self._vector}.get(mode, self._hybrid)(query, deep)

        def keep(doc: Document) -> bool:
            meta = doc.metadata
            if kind != "all" and meta["kind"] != kind:
                return False
            if meta["kind"] == "shift_report":
                if line and meta["line"] != line:
                    return False
                if week and meta["week"] != int(week):
                    return False
            return True

        return [
            {"source_id": d.metadata["source_id"], "kind": d.metadata["kind"], "section": d.metadata["section"],
             "text": d.page_content, "score": round(s, 4)}
            for d, s in hits if keep(d)
        ][:k]


_KB: KnowledgeBase | None = None


def get_knowledge_base() -> KnowledgeBase:
    global _KB
    if _KB is None:
        _KB = KnowledgeBase()
        _KB.build()
    return _KB


def format_hits_for_llm(hits: list[dict]) -> str:
    """Search results as text for a prompt, with source ids for citations."""
    if not hits:
        return "No matching documents found."
    return "\n\n".join(f'<source id="{h["source_id"]}">\n{h["text"]}\n</source>' for h in hits)
