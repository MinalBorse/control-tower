"""
voice.py
========
ASK BY VOICE: record a question in the browser (Streamlit's audio input), turn it into text, and run the normal
investigation. Turning speech into text needs a SPEECH MODEL, so this works when one of these is available:

    1. faster-whisper installed locally (no data leaves the computer):  uv add faster-whisper
    2. an OpenAI key in .env (OPENAI_API_KEY) for its transcription API

Without either, transcribe() returns None and the app says exactly what to set up. The question then goes through
the same guard, routing and approval as a typed question: speaking does not skip any safety step.
"""

import io
import os


def backend() -> str | None:
    try:
        import faster_whisper  # noqa: F401
        return "local (faster-whisper)"
    except ImportError:
        pass
    return "OpenAI transcription API" if os.getenv("OPENAI_API_KEY") else None


def transcribe(audio_bytes: bytes) -> str | None:
    which = backend()
    if which is None:
        return None
    if which.startswith("local"):
        import tempfile

        from faster_whisper import WhisperModel
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(audio_bytes)
        segments, _ = WhisperModel("base").transcribe(f.name)
        return " ".join(s.text.strip() for s in segments)
    from openai import OpenAI
    audio = io.BytesIO(audio_bytes)
    audio.name = "question.wav"
    return OpenAI().audio.transcriptions.create(model="whisper-1", file=audio).text
