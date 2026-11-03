"""
schemas.py
==========
Pydantic shapes for AI answers (Sprint 1: structured output).
"""

from typing import Literal

from pydantic import BaseModel, Field

Specialist = Literal["maintenance", "plan_adherence", "otif", "sales", "finance_logistics", "enterprise", "cyber", "scrt", "qse", "o2c", "procs", "csr", "treasury", "esg", "legal", "tax", "plm", "energy", "strategy"]


class RouteDecision(BaseModel):
    """What the router (live mode) decides about a question."""

    in_scope: bool = Field(description="False if the question is not about the plant's machines, production, deliveries or sales")
    specialists: list[Specialist] = Field(description="Which specialists hold the evidence")
    reason: str = Field(description="One sentence why")


class Action(BaseModel):
    action: str = Field(description="One concrete action, starting with a verb")
    owner: str = Field(description="Role, e.g. production planner, buyer, sales director")
    project: Specialist


class TowerAnswer(BaseModel):
    """The Control Tower's final answer to a cross-project question."""

    headline: str = Field(description="One sentence, max 20 words")
    answer: str = Field(description="3-6 sentences: the chain from first cause to last effect, with numbers from the evidence")
    chain_ids: list[str] = Field(description="Ids of the cause chains used, e.g. ['fischer']")
    actions: list[Action] = Field(description="0-5 actions; empty if the question needs no action")
    confidence: Literal["low", "medium", "high"]
