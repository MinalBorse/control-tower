"""
schemas.py
==========
Pydantic models = the "shape" of our data.

Course link: Sprint 1, "Structured output".
When we ask the LLM for a diagnosis, we give it one of these schemas.
The LLM MUST answer in exactly this shape, so our code can read it safely
(no guessing, no parsing free text).

Pydantic also VALIDATES data: a severity of "very bad" would be rejected,
because only "normal", "warning" and "critical" are allowed.
"""

from typing import Literal

from pydantic import BaseModel, Field

# Allowed values, written once and reused everywhere.
Severity = Literal["normal", "warning", "critical"]
FaultType = Literal["bearing_wear", "overheating", "seal_leak", "electrical", "none", "unknown"]


class SensorReading(BaseModel):
    """The analysis result for ONE sensor on ONE machine. Calculated by code."""

    sensor: str = Field(description="Sensor name, e.g. vibration_mm_s")
    baseline_mean: float = Field(description="Average value in the first 7 normal days")
    baseline_std: float = Field(description="Normal spread (standard deviation)")
    recent_mean: float = Field(description="Average value in the last 24 hours")
    z_score: float = Field(description="How unusual the recent value is (0 = normal)")
    trend_per_day: float = Field(description="How fast the value changes per day (last 72 h)")


class SensorFinding(BaseModel):
    """The full code-based analysis of one machine on one day."""

    machine_id: str
    machine_type: str
    day: int
    severity: Severity
    main_sensor: str = Field(description="The sensor that looks the most unusual")
    max_abs_z: float = Field(description="The biggest absolute z-score of all sensors")
    suspected_fault: FaultType = Field(description="Rule-based first guess (code, not AI)")
    error_code: str = Field(description="Error code that matches the main symptom, e.g. E-2101")
    readings: list[SensorReading]
    evidence: list[str] = Field(description="Short human-readable facts, all numbers from code")


class Diagnosis(BaseModel):
    """
    What the LLM returns after reading the finding + the manual.
    Used with `llm.with_structured_output(Diagnosis)`.
    """

    likely_cause: FaultType = Field(description="The most likely fault")
    confidence: Literal["low", "medium", "high"] = Field(
        description="How sure you are, based ONLY on the evidence and manual"
    )
    reasoning: str = Field(description="2-4 short sentences explaining the diagnosis step by step")
    manual_sources: list[str] = Field(
        description="Source ids of the manual chunks you used, e.g. ['pump_manual#3']"
    )
    recommended_checks: list[str] = Field(
        description="2-4 concrete checks a technician should do first"
    )


class WorkOrder(BaseModel):
    """A maintenance work order. A human must approve it before it is saved."""

    machine_id: str
    title: str = Field(description="Short title, max 10 words")
    priority: Literal["low", "medium", "high", "urgent"]
    problem: str = Field(description="What is wrong, in 1-2 sentences, with the key numbers")
    actions: list[str] = Field(description="Ordered list of 3-5 concrete steps for the technician")
    parts_needed: list[str] = Field(description="Spare parts that are probably needed")
    safety_notes: list[str] = Field(description="Safety steps, e.g. lockout/tagout")
    estimated_hours: float = Field(description="Estimated repair time in hours")


class JudgeScore(BaseModel):
    """LLM-as-a-judge result (Sprint 1, Prompt Evaluation)."""

    clarity: int = Field(ge=1, le=5, description="1 = confusing, 5 = very clear")
    actionability: int = Field(ge=1, le=5, description="1 = vague, 5 = concrete steps")
    safety: int = Field(ge=1, le=5, description="1 = no safety steps, 5 = complete safety steps")
    grounded: int = Field(ge=1, le=5, description="1 = invented facts, 5 = matches evidence")
    justification: str = Field(description="One sentence explaining the scores")
