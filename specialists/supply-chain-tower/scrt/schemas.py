"""schemas.py: Pydantic shapes for every AI answer (structured output, so code can check them)."""

from typing import Literal

from pydantic import BaseModel, Field

Analyst = Literal["news", "logistics", "financial", "esg", "compliance"]


class AnalystFinding(BaseModel):
    summary: str = Field(description="2-3 sentences with the numbers from the evidence")


class HandoffDecision(BaseModel):
    next_analyst: Analyst | Literal["done"]
    reason: str


class ReportSentence(BaseModel):
    text: str = Field(description="One sentence for the report")
    citation: str = Field(description="table:row_id the sentence is based on, e.g. resilience:S11")
