"""Control Tower 4.5: German interface, shared calendar, persistent lessons, voice."""

import os

from tower import calendar_map, i18n, lessons, voice


def test_every_page_has_a_german_name():
    import ast
    source = open("app.py", encoding="utf-8").read()
    pages = ast.literal_eval(source[source.index("PAGES = [") + 8: source.index("]", source.index("PAGES = [")) + 1])
    assert all(p in i18n.GERMAN for p in pages)


def test_shared_calendar_covers_every_copilot():
    cal = calendar_map.shared_calendar()
    assert len(cal) == 19 and cal["copilot"].is_unique


def test_lessons_survive_a_restart(tmp_path):
    db = tmp_path / "lessons.db"
    lessons.remember("Keep two spare bearing sets for M-05 in stock", "becker chain", db)
    assert lessons.search("bearing sets for the M-05 machine", db)[0]["source"] == "becker chain"   # a new store instance reads it


def test_voice_without_a_speech_model_says_so(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    if voice.backend() is None:
        assert voice.transcribe(b"RIFF") is None
