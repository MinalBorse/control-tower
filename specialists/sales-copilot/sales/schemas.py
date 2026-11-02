"""
schemas.py
==========
Pydantic models = the exact SHAPE of AI answers (Sprint 1: structured output).
"""

from typing import Literal

from pydantic import BaseModel, Field

Owner = Literal["sales rep", "sales director", "sales controller", "production planner", "customer service"]


class VarianceDriver(BaseModel):
    """What the variance investigator returns."""

    driver: Literal["price", "volume", "mix", "unknown"] = Field(description="The biggest effect")
    direction: Literal["positive", "negative"]
    confidence: Literal["low", "medium", "high"]
    business_reason: str = Field(description="What happened in the business, e.g. 'customer moved volume to a competitor'")
    explanation: str = Field(description="2-4 sentences with the numbers")
    one_time: bool = Field(description="True if the variance will probably not repeat")
    key_facts: list[str] = Field(description="2-4 facts with numbers, all from tool results")
    evidence_sources: list[str] = Field(description="CRM note ids or document ids used")


class Action(BaseModel):
    action: str = Field(description="One concrete action, starting with a verb")
    owner: Owner
    due_in_days: int = Field(ge=1, le=60)
    source_id: str = Field(description="Policy source id that recommends this action")


class Commentary(BaseModel):
    """Management commentary for one customer-month."""

    headline: str = Field(description="Max 12 words")
    commentary: str = Field(description="3-5 sentences: number, driver, reason, action, one-time or not")
    actions: list[Action] = Field(description="1-3 actions")


class ForecastDiagnosis(BaseModel):
    """What the forecast investigator returns for one sales rep."""

    pattern: Literal["over_forecasting", "under_forecasting", "volatile", "accurate", "unknown"]
    confidence: Literal["low", "medium", "high"]
    likely_reason: str = Field(description="Why the rep forecasts like this, from CRM notes")
    explanation: str = Field(description="2-4 sentences with bias, WAPE and examples")
    key_facts: list[str]
    evidence_sources: list[str]


class CoachingNote(BaseModel):
    summary: str = Field(description="One sentence: the pattern and its effect")
    coaching_points: list[str] = Field(description="2-3 concrete changes for the rep")
    correction: str = Field(description="How to adjust the next forecast, using the correction factor")
    sources: list[str]


class JudgeScore(BaseModel):
    clarity: int = Field(ge=1, le=5)
    actionability: int = Field(ge=1, le=5)
    fits_driver: int = Field(ge=1, le=5, description="Does the text explain the real driver?")
    tone: int = Field(ge=1, le=5, description="Neutral, factual, no blame")
    justification: str
