"""Tests for the RAG knowledge base (runs with the offline demo embeddings)."""

from copilot.knowledge_base import format_hits_for_llm, get_knowledge_base


def test_manuals_are_chunked():
    assert len(get_knowledge_base().chunks) > 10


def test_hybrid_finds_error_code_section():
    hits = get_knowledge_base().search("E-4012 pump pressure low", k=3, mode="hybrid")
    assert any(h["source_id"].startswith("pump_manual") and "E-4012" in h["section"] for h in hits)


def test_keyword_search_finds_part_number():
    hits = get_knowledge_base().search("MS-200-K", k=2, mode="keyword")
    assert all(h["source_id"].startswith("pump_manual") for h in hits)


def test_llm_text_contains_source_ids():
    hits = get_knowledge_base().search("lockout", k=1)
    assert f'source id="{hits[0]["source_id"]}"' in format_hits_for_llm(hits)
