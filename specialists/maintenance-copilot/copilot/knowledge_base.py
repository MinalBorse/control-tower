"""
knowledge_base.py
=================
The RAG (Retrieval-Augmented Generation) part. Course link: Sprint 2, Parts 2 and 3.

The 4 RAG steps from the course, and where they happen here:
    Step 1  Knowledge base   -> `build()`: load manuals, split into chunks, embed, store
    Step 2  User query       -> someone calls `search("pressure dropping on pump")`
    Step 3  Retrieval        -> `search()` finds the best chunks (keyword, vector or hybrid)
    Step 4  Augmented answer -> done later by the LLM in workflow.py / assistant.py

Why HYBRID search? (Sprint 2: "When to use which retrieval method?")
- Error codes like "E-4012" and part numbers like "MS-200-K" need EXACT matches.
  Keyword search (BM25) is great at that. Vector search can "blur" codes.
- Questions like "why is the machine shaking?" need MEANING.
  Vector search is great at that ("shaking" is close to "vibration").
- Hybrid = run both and merge the two rankings. Best of both worlds.

How we merge: Reciprocal Rank Fusion (RRF)
    score = 1 / (60 + rank_in_keyword_list) + 1 / (60 + rank_in_vector_list)
    A chunk that ranks high in BOTH lists gets the highest total score.
"""

import re

import chromadb
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

from copilot import config
from copilot.llm import embeddings_name, get_embeddings

RRF_K = 60  # the standard constant used in Reciprocal Rank Fusion


def _tokenize(text: str) -> list[str]:
    """Split text into lowercase words. Keeps codes like 'e-4012' together."""
    return re.findall(r"[a-z0-9\-]+", text.lower())


class KnowledgeBase:
    """Holds the manual chunks and both search indexes (BM25 + ChromaDB)."""

    def __init__(self):
        self.chunks: list[Document] = []
        self.bm25: BM25Okapi | None = None
        self.collection = None
        self.embeddings = get_embeddings()

    # -------------------------------------------------------------------
    # Step 1: build the knowledge base
    # -------------------------------------------------------------------
    def build(self) -> None:
        """Load -> split -> embed -> store. Only does the heavy work once."""
        self.chunks = self._load_and_split()

        # Keyword index (BM25). It lives in memory and is fast to rebuild.
        self.bm25 = BM25Okapi([_tokenize(c.page_content) for c in self.chunks])

        # Vector index (ChromaDB). It is saved on disk in storage/chroma.
        client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        # One collection per embedding model, so demo vectors and real vectors never mix.
        collection_name = "manuals-" + re.sub(r"[^a-zA-Z0-9]", "-", embeddings_name()).strip("-")
        self.collection = client.get_or_create_collection(
            name=collection_name,
            embedding_function=None,                 # we give ChromaDB our own vectors
            metadata={"hnsw:space": "cosine"},       # cosine similarity (Sprint 2)
        )

        # Only embed if the collection is empty or out of date (saves API cost).
        if self.collection.count() != len(self.chunks):
            existing = self.collection.get()["ids"]
            if existing:
                self.collection.delete(ids=existing)
            texts = [c.page_content for c in self.chunks]
            self.collection.add(
                ids=[c.metadata["source_id"] for c in self.chunks],
                documents=texts,
                embeddings=self.embeddings.embed_documents(texts),
                metadatas=[c.metadata for c in self.chunks],
            )

    def _load_and_split(self) -> list[Document]:
        """
        Load every markdown manual and split it in two passes:
        1. By headings (## ...), so one chunk = one topic, e.g. one error code.
        2. Long sections are cut again by size, with overlap (Sprint 2, "Splitting").
        """
        header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[("#", "manual"), ("##", "section")],
            strip_headers=False,
        )
        size_splitter = RecursiveCharacterTextSplitter(
            chunk_size=config.CHUNK_SIZE,
            chunk_overlap=config.CHUNK_OVERLAP,
        )

        chunks: list[Document] = []
        for path in sorted(config.MANUALS_DIR.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            sections = header_splitter.split_text(text)
            pieces = size_splitter.split_documents(sections)

            for number, piece in enumerate(pieces):
                manual_title = piece.metadata.get("manual", path.stem)
                section_title = piece.metadata.get("section", "")
                # Put the titles INTO the text, so both search types can see them.
                piece.page_content = f"[{manual_title} | {section_title}]\n{piece.page_content}"
                piece.metadata = {
                    "source_id": f"{path.stem}#{number}",   # e.g. "pump_manual#3"
                    "file": path.name,
                    "manual": manual_title,
                    "section": section_title,
                }
                chunks.append(piece)
        return chunks

    # -------------------------------------------------------------------
    # Step 3: retrieval
    # -------------------------------------------------------------------
    def keyword_search(self, query: str, k: int) -> list[tuple[Document, float]]:
        """BM25 keyword search: best for exact words, codes and part numbers."""
        scores = self.bm25.get_scores(_tokenize(query))
        ranked = sorted(zip(self.chunks, scores), key=lambda pair: pair[1], reverse=True)
        return [(doc, float(score)) for doc, score in ranked[:k] if score > 0]

    def vector_search(self, query: str, k: int) -> list[tuple[Document, float]]:
        """Vector search: best for meaning ("shaking" ~ "vibration")."""
        result = self.collection.query(
            query_embeddings=[self.embeddings.embed_query(query)],
            n_results=min(k, len(self.chunks)),
        )
        by_id = {c.metadata["source_id"]: c for c in self.chunks}
        hits = []
        for source_id, distance in zip(result["ids"][0], result["distances"][0]):
            similarity = 1.0 - float(distance)    # cosine distance -> similarity
            hits.append((by_id[source_id], similarity))
        return hits

    def hybrid_search(self, query: str, k: int) -> list[tuple[Document, float]]:
        """Run both searches and merge them with Reciprocal Rank Fusion."""
        candidates = k * 3  # look a bit deeper in each list before merging
        fused: dict[str, float] = {}
        by_id: dict[str, Document] = {}

        for result_list in (self.keyword_search(query, candidates), self.vector_search(query, candidates)):
            for rank, (doc, _score) in enumerate(result_list, start=1):
                source_id = doc.metadata["source_id"]
                by_id[source_id] = doc
                fused[source_id] = fused.get(source_id, 0.0) + 1.0 / (RRF_K + rank)

        best = sorted(fused.items(), key=lambda pair: pair[1], reverse=True)[:k]
        return [(by_id[source_id], score) for source_id, score in best]

    def search(self, query: str, k: int = config.TOP_K, mode: str = "hybrid") -> list[dict]:
        """
        The one function the rest of the app uses.
        Returns plain dictionaries, easy to show in the UI or give to the LLM.
        """
        if mode == "keyword":
            hits = self.keyword_search(query, k)
        elif mode == "vector":
            hits = self.vector_search(query, k)
        else:
            hits = self.hybrid_search(query, k)

        return [
            {
                "source_id": doc.metadata["source_id"],
                "manual": doc.metadata["manual"],
                "section": doc.metadata["section"],
                "text": doc.page_content,
                "score": round(score, 4),
            }
            for doc, score in hits
        ]


# ---------------------------------------------------------------------------
# One shared knowledge base for the whole app (built on first use).
# ---------------------------------------------------------------------------
_KB: KnowledgeBase | None = None


def get_knowledge_base() -> KnowledgeBase:
    global _KB
    if _KB is None:
        _KB = KnowledgeBase()
        _KB.build()
    return _KB


def format_hits_for_llm(hits: list[dict]) -> str:
    """Turn search results into text for the prompt, WITH source ids (for citations)."""
    if not hits:
        return "No matching manual sections found."
    return "\n\n".join(f"<source id=\"{h['source_id']}\">\n{h['text']}\n</source>" for h in hits)
