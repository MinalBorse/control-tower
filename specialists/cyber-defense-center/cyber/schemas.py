"""
schemas.py
==========
Pydantic shapes for every AI answer (Sprint 1: structured output). Code can check these shapes,
which is impossible with free text.
"""

from typing import Literal

from pydantic import BaseModel, Field

Analyst = Literal["email", "identity", "endpoint", "network", "ot", "data"]


class AnalystFinding(BaseModel):
    summary: str = Field(description="2-3 sentences: what happened in your area, with times and names")
    malicious: bool = Field(description="True if your evidence shows attacker activity")


class HandoffDecision(BaseModel):
    """Swarm handoff: which analyst should continue the investigation."""

    next_analyst: Analyst | Literal["done"]
    reason: str = Field(description="One sentence why, e.g. 'the attacker moved from the laptop to a server'")


class ChallengeVerdict(BaseModel):
    """The challenger tries to DISPROVE the incident before a human sees it."""

    verdict: Literal["confirmed", "benign", "uncertain"]
    strongest_counter_argument: str = Field(description="The best innocent explanation you could find")
    why_it_fails_or_holds: str
