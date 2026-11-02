"""
tools.py
========
The tools our chat agent can call. Course links:
- Sprint 2 Part 4: tools = functions the LLM can call (name, description, input schema).
  "Keep tools focused": each tool does ONE thing.
- Sprint 3 Part 2: `ToolRuntime` gives a tool access to the agent's
  CONTEXT (fixed settings, e.g. today's day) and STATE (data that changes).
  The LLM never sees these. They are a "backdoor" only the tool code uses.
- Sprint 3 Part 2: a tool can UPDATE the state by returning a `Command`.
- Sprint 3 Current Technologies: "tool call auto-repair". We fix small input
  mistakes (like "m7" instead of "M-07") instead of failing.

IMPORTANT: every tool here is READ-ONLY, except `propose_memory`, and even that
one only creates a PENDING fact that a human must approve (least privilege).
"""

import re
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd
from langchain.agents import AgentState
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from copilot import config, memory
from copilot.analysis import analyze_machine, list_machines
from copilot.data_generator import load_sensor_data
from copilot.knowledge_base import format_hits_for_llm, get_knowledge_base

# ---------------------------------------------------------------------------
# Context and State for the agent
# ---------------------------------------------------------------------------


@dataclass
class CopilotContext:
    """
    CONTEXT = fixed for one conversation turn, never changed by the agent.
    (Course: "Context is immutable configuration".)
    """

    day: int = 30                       # the "today" we replay up to
    plant_name: str = config.PLANT_NAME
    user_role: str = "technician"


class CopilotState(AgentState):
    """
    STATE = changes during the conversation and is saved by the checkpointer.
    AgentState already contains `messages`. We add our own field:
    which machines have been discussed in this chat so far.
    """

    machines_discussed: list[str]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_sensors() -> pd.DataFrame:
    """Load the sensor data once and keep it in memory (lru_cache)."""
    return load_sensor_data()


def normalize_machine_id(raw: str) -> str | None:
    """
    "Tool call auto-repair": turn sloppy input into a valid machine id.
        "m7", "M7", "machine 7", "M-7", "M-07"  ->  "M-07"
    Returns None if we cannot understand it.
    """
    match = re.search(r"(\d+)", raw or "")
    if not match:
        return None
    candidate = f"M-{int(match.group(1)):02d}"
    return candidate if candidate in list_machines(get_sensors()) else None


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@tool
def get_machine_status(machine_id: str, runtime: ToolRuntime[CopilotContext, CopilotState]) -> Command:
    """Get the current sensor analysis of ONE machine: severity, unusual sensors,
    z-scores and trends. Use this for any question about how a machine is doing.
    machine_id looks like 'M-01' ... 'M-08'."""
    fixed_id = normalize_machine_id(machine_id)
    if fixed_id is None:
        valid = ", ".join(list_machines(get_sensors()))
        content = f"Unknown machine '{machine_id}'. Valid machine ids: {valid}."
        return Command(update={"messages": [ToolMessage(content=content, tool_call_id=runtime.tool_call_id)]})

    # CONTEXT: read "today" from the runtime context (the LLM cannot change it).
    day = runtime.context.day if runtime.context else 30
    finding = analyze_machine(get_sensors(), fixed_id, up_to_day=day)

    content = (
        f"Machine {finding.machine_id} ({finding.machine_type}) on day {finding.day}: "
        f"severity = {finding.severity.upper()}, main sensor = {finding.main_sensor}, "
        f"max |z| = {finding.max_abs_z}, matching error code = {finding.error_code}, "
        f"rule-based guess = {finding.suspected_fault}.\nEvidence:\n- " + "\n- ".join(finding.evidence)
    )

    # STATE: remember which machines were discussed (read old list, add the new one).
    discussed = list(runtime.state.get("machines_discussed", []) or [])
    if fixed_id not in discussed:
        discussed.append(fixed_id)

    # A Command updates the state AND gives the tool result back as a ToolMessage.
    return Command(
        update={
            "machines_discussed": discussed,
            "messages": [ToolMessage(content=content, tool_call_id=runtime.tool_call_id)],
        }
    )


@tool
def search_manuals(query: str) -> str:
    """Search the machine service manuals and safety rules (hybrid keyword + meaning search).
    Use for error codes (e.g. E-4012), part numbers, repair steps, normal ranges and safety.
    Returns manual sections with source ids to cite."""
    hits = get_knowledge_base().search(query, k=config.TOP_K, mode="hybrid")
    return format_hits_for_llm(hits)


@tool
def get_repair_history(machine_id: str) -> str:
    """Get past repairs and approved remembered facts for ONE machine.
    Use when asked what happened to a machine before, or how often it fails."""
    fixed_id = normalize_machine_id(machine_id)
    if fixed_id is None:
        return f"Unknown machine '{machine_id}'."

    repairs = memory.get_repair_history(fixed_id)
    facts = memory.get_facts(fixed_id)

    lines = [f"Repair history for {fixed_id}:"]
    lines += [f"- {r['repair_date']}: {r['fault']}, {r['action']} ({r['notes']})" for r in repairs] or ["- none"]
    lines.append("Remembered facts (approved by a human):")
    lines += [f"- {f['fact']}" for f in facts] or ["- none"]
    return "\n".join(lines)


@tool
def propose_memory(fact: str, machine_id: str = "") -> str:
    """Propose a lasting fact to remember for future sessions, e.g.
    'M-03 is in a dusty room, oil cooler clogs every 2 months'.
    The fact is NOT saved yet: a human must approve it on the Memory page."""
    fixed_id = normalize_machine_id(machine_id) if machine_id else None
    fact_id = memory.propose_fact(fact.strip()[:300], fixed_id)
    return f"Proposed memory #{fact_id} is waiting for human approval on the Memory page."


# The list the agent receives.
ALL_TOOLS = [get_machine_status, search_manuals, get_repair_history, propose_memory]
