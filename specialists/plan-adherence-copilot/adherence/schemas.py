"""
schemas.py
==========
Pydantic models = the exact SHAPE of AI answers (Sprint 1: structured output).
The LLM must fill these fields, so our code can read the answer safely.
Literal[...] means only these values are allowed; anything else is rejected.
"""

from typing import Literal

from pydantic import BaseModel, Field

Cause = Literal["breakdown", "changeover", "scrap", "material_shortage", "rush_order", "unknown"]


class RootCause(BaseModel):
    """What the investigator agent returns for one missed line-week."""

    cause: Cause = Field(description="The main reason the line missed its target")
    confidence: Literal["low", "medium", "high"]
    explanation: str = Field(description="2-4 sentences: what happened, when, and how it hit the KPIs")
    lost_units_estimate: int = Field(description="Units lost by this cause, taken from tool results")
    key_facts: list[str] = Field(description="2-4 short facts with numbers, all from tool results")
    evidence_sources: list[str] = Field(description="Source ids of shift reports or documents used")


class CorrectiveAction(BaseModel):
    action: str = Field(description="One concrete action, starting with a verb")
    owner: Literal["production planner", "shift leader", "maintenance", "quality", "logistics", "sales"]
    due_in_days: int = Field(ge=1, le=30)
    source_id: str = Field(description="Procedure source id that recommends this action")


class ActionPlan(BaseModel):
    """Corrective actions a planner must approve."""

    summary: str = Field(description="One sentence: the miss and its cause")
    actions: list[CorrectiveAction] = Field(description="2-4 actions")


class JudgeScore(BaseModel):
    """LLM-as-a-judge (Sprint 1)."""

    clarity: int = Field(ge=1, le=5)
    actionability: int = Field(ge=1, le=5)
    fits_cause: int = Field(ge=1, le=5, description="Do the actions fix the stated root cause?")
    grounded: int = Field(ge=1, le=5, description="Are all facts supported by the evidence?")
    justification: str
