"""
schemas.py
==========
Pydantic models = the exact SHAPE of AI answers (Sprint 1: structured output).
Literal[...] = only these values are allowed.
"""

from typing import Literal

from pydantic import BaseModel, Field

OutboundCause = Literal["late_production", "warehouse_delay", "carrier_delay", "stock_out", "picking_error", "unknown"]
InboundCause = Literal["late_dispatch", "transport_delay", "supplier_shortage", "quality_rejection", "unknown"]
Owner = Literal["production planner", "warehouse", "logistics", "customer service", "sales", "buyer", "quality"]


class OutboundRootCause(BaseModel):
    cause: OutboundCause = Field(description="Main reason the customer's deliveries failed")
    confidence: Literal["low", "medium", "high"]
    upstream_reason: str = Field(description="What happened further back in the chain, e.g. 'C-12 shortage at Kontakt GmbH'. Empty if none.")
    explanation: str = Field(description="2-4 sentences: what failed, when, and why")
    key_facts: list[str] = Field(description="2-4 facts with numbers, all from tool results")
    evidence_sources: list[str] = Field(description="Note ids or document ids used")


class InboundRootCause(BaseModel):
    cause: InboundCause
    confidence: Literal["low", "medium", "high"]
    explanation: str = Field(description="2-4 sentences")
    key_facts: list[str] = Field(description="2-4 facts with numbers, all from tool results")
    evidence_sources: list[str]


class Action(BaseModel):
    action: str = Field(description="One concrete action, starting with a verb")
    owner: Owner
    due_in_days: int = Field(ge=1, le=30)
    source_id: str = Field(description="Policy source id that recommends this action")


class OutboundPlan(BaseModel):
    summary: str = Field(description="One sentence: what failed and why")
    actions: list[Action] = Field(description="2-4 internal actions")
    customer_message: str = Field(description="Short, polite message to the customer: what happened, new date, what we change")


class SupplierEscalation(BaseModel):
    subject: str
    email_body: str = Field(description="Factual, polite email to the supplier listing failures, contract clause and requests")
    requested_actions: list[str] = Field(description="2-3 things we ask the supplier to do")
    contract_sources: list[str] = Field(description="Contract or policy source ids cited")


class JudgeScore(BaseModel):
    clarity: int = Field(ge=1, le=5)
    actionability: int = Field(ge=1, le=5)
    fits_cause: int = Field(ge=1, le=5)
    tone: int = Field(ge=1, le=5, description="Polite, factual, no blame")
    justification: str
