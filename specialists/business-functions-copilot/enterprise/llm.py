"""
llm.py
======
Everything about talking to the AI models lives here.

Course links:
- Sprint 1: OpenRouter is OpenAI-compatible, so we use the normal OpenAI client
  (here: LangChain's ChatOpenAI) and only change `base_url` and the API key.
- Sprint 1: model settings (temperature, reasoning effort).
- Sprint 3 Current Technologies: "dynamic model choice" = cheap model for easy
  steps, strong model for hard steps.
- Sprint 1 project task: show the user the cost of their prompts.
"""

import hashlib
import math
import re
import threading

import requests
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from enterprise import config

# ---------------------------------------------------------------------------
# 1. Cost tracking
# ---------------------------------------------------------------------------


class CostTracker(BaseCallbackHandler):
    """
    A LangChain "callback": LangChain calls `on_llm_end` after EVERY model call.
    We read how many tokens were used and add them up.

    One tracker object is shared by the whole app (see `COST_TRACKER` below).
    """

    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()   # Streamlit can run things in parallel threads
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost_usd = 0.0
        self.calls_per_model: dict[str, int] = {}

    def on_llm_end(self, response, **kwargs):
        """Called by LangChain after each LLM call."""
        for generation_list in response.generations:
            for generation in generation_list:
                message = getattr(generation, "message", None)
                usage = getattr(message, "usage_metadata", None) or {}
                model_name = (getattr(message, "response_metadata", {}) or {}).get("model_name", "unknown")

                input_tokens = usage.get("input_tokens", 0)
                output_tokens = usage.get("output_tokens", 0)

                # Price per token comes from OpenRouter's /models endpoint.
                prices = get_model_prices().get(model_name, {})
                cost = input_tokens * prices.get("prompt", 0.0) + output_tokens * prices.get("completion", 0.0)

                with self._lock:
                    self.calls += 1
                    self.input_tokens += input_tokens
                    self.output_tokens += output_tokens
                    self.cost_usd += cost
                    self.calls_per_model[model_name] = self.calls_per_model.get(model_name, 0) + 1

    def summary(self) -> dict:
        """A small dictionary the UI can show."""
        return {
            "llm_calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": round(self.cost_usd, 5),
            "calls_per_model": dict(self.calls_per_model),
        }


# One shared tracker for the whole app.
COST_TRACKER = CostTracker()

_PRICE_CACHE: dict | None = None


def get_model_prices() -> dict:
    """
    Download current prices from OpenRouter ONCE, then keep them in memory.

    Prices change often, so reading them live is better than hard-coding.
    If the download fails (no internet), we return an empty dict and the
    cost simply shows as 0 instead of crashing the app.
    """
    global _PRICE_CACHE
    if _PRICE_CACHE is not None:
        return _PRICE_CACHE
    try:
        response = requests.get(f"{config.OPENROUTER_BASE_URL}/models", timeout=10)
        response.raise_for_status()
        _PRICE_CACHE = {
            model["id"]: {
                # OpenRouter gives the price PER TOKEN as a string, e.g. "0.0000025"
                "prompt": float(model["pricing"].get("prompt", 0) or 0),
                "completion": float(model["pricing"].get("completion", 0) or 0),
            }
            for model in response.json().get("data", [])
        }
    except Exception:
        _PRICE_CACHE = {}
    return _PRICE_CACHE


# ---------------------------------------------------------------------------
# 2. Chat models
# ---------------------------------------------------------------------------


def get_chat_model(kind: str = "cheap") -> ChatOpenAI | None:
    """
    Return a chat model, or None when we are in demo mode (no API key).

    kind = "cheap"  -> fast, low-cost model for routine steps
    kind = "strong" -> better model for diagnosis and hard reasoning
    """
    if config.DEMO_MODE:
        return None

    if kind == "strong":
        model_name = config.STRONG_MODEL
        effort = config.STRONG_REASONING_EFFORT
    else:
        model_name = config.CHEAP_MODEL
        effort = config.CHEAP_REASONING_EFFORT

    return ChatOpenAI(
        model=model_name,
        api_key=config.OPENROUTER_API_KEY,
        base_url=config.OPENROUTER_BASE_URL,
        temperature=config.TEMPERATURE,
        # OpenRouter's portable way to set reasoning effort (Sprint 1, LLM settings).
        extra_body={"reasoning": {"effort": effort}},
        callbacks=[COST_TRACKER],
        timeout=60,
        max_retries=2,
    )


# ---------------------------------------------------------------------------
# 3. Embeddings (for the vector database)
# ---------------------------------------------------------------------------


class SimpleHashEmbeddings(Embeddings):
    """
    A tiny, FREE, offline embedding model for demo mode.

    How it works (bag of words):
    1. Split the text into lowercase words.
    2. Each word is hashed to one of 512 "buckets".
    3. The vector counts how often each bucket was hit.
    4. We normalise the vector to length 1 (so cosine similarity works).

    It only understands shared WORDS, not MEANING. A real embedding model
    (used when you have an API key) understands that "shaking" and "vibration"
    are related. This class just keeps the app runnable without a key.
    """

    DIMENSIONS = 512

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.DIMENSIONS
        words = re.findall(r"[a-z0-9\-]+", text.lower())
        for word in words:
            bucket = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.DIMENSIONS
            vector[bucket] += 1.0
        length = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / length for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def get_embeddings() -> Embeddings:
    """Real embeddings through OpenRouter, or the simple offline version in demo mode."""
    if config.DEMO_MODE:
        return SimpleHashEmbeddings()
    return OpenAIEmbeddings(
        model=config.EMBEDDING_MODEL,
        api_key=config.OPENROUTER_API_KEY,
        base_url=config.OPENROUTER_BASE_URL,
        # OpenRouter models are not OpenAI models, so skip OpenAI's local token check.
        check_embedding_ctx_length=False,
    )


def embeddings_name() -> str:
    """Used to give each embedding model its own vector collection."""
    return "simple-hash" if config.DEMO_MODE else config.EMBEDDING_MODEL
