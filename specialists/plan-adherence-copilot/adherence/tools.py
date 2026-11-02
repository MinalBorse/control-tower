"""
tools.py
========
Tools the agents can call (Sprint 2 Part 4: focused, single-purpose tools).

- Every tool is READ-ONLY, except `propose_memory`, which only creates a PENDING
  fact that a human must approve (least privilege).
- `get_line_kpis` shows Sprint 3 Part 2: it reads the CONTEXT (plant name) and
  STATE (lines already discussed) through `ToolRuntime`, and updates the state
  by returning a `Command`.
- Input repair ("line 2", "l2", "2" -> "L2"): small LLM mistakes are fixed
  instead of failing (Current Technologies: tool-call auto-repair).
- All numbers come from kpis.py (code). The LLM only reads them.
"""

import re
from dataclasses import dataclass

from langchain.agents import AgentState
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from adherence import config, kpis, memory
from adherence.knowledge_base import format_hits_for_llm, get_knowledge_base


@dataclass
class PlantContext:
    """CONTEXT: fixed during one run, the LLM cannot change it."""

    plant_name: str = config.PLANT_NAME
    user_role: str = "production planner"


class PlantState(AgentState):
    """STATE: saved per thread. AgentState already has `messages`."""

    lines_discussed: list[str]


# ---------------------------------------------------------------------------
# Input repair
# ---------------------------------------------------------------------------
def normalize_line(raw) -> str | None:
    """'line 2', 'L2', 'l-2', '2' -> 'L2'. None if unknown."""
    match = re.search(r"(\d+)", str(raw or ""))
    candidate = f"L{int(match.group(1))}" if match else None
    return candidate if candidate in kpis.lines() else None


def normalize_week(raw) -> int | None:
    """'week 3', 'W3', 3 -> 3. None if unknown."""
    match = re.search(r"(\d+)", str(raw or ""))
    week = int(match.group(1)) if match else None
    return week if week in kpis.weeks() else None


def _bad_input(line, week) -> str | None:
    if normalize_line(line) is None:
        return f"Unknown line '{line}'. Valid lines: {', '.join(kpis.lines())}."
    if week is not None and normalize_week(week) is None:
        return f"Unknown week '{week}'. Valid weeks: {', '.join(map(str, kpis.weeks()))}."
    return None


def _table_text(frame) -> str:
    return "No rows." if frame.empty else frame.to_string(index=False)


# ---------------------------------------------------------------------------
# KPI tools
# ---------------------------------------------------------------------------
@tool
def get_line_kpis(line: str, week: int, runtime: ToolRuntime[PlantContext, PlantState]) -> Command:
    """Weekly plan vs produced, volume compliance and schedule compliance for ONE line (L1, L2, L3) and week (1-4)."""
    error = _bad_input(line, week)
    if error:
        return Command(update={"messages": [ToolMessage(content=error, tool_call_id=runtime.tool_call_id)]})

    line, week = normalize_line(line), normalize_week(week)
    k = kpis.line_week_kpis(line, week)
    text = (
        f"{k['line']} ({k['line_name']}), week {week}: planned {k['planned']} units, produced {k['produced']} "
        f"(of which {k['produced_on_plan']} on plan and {k['produced_off_plan']} not in the plan). "
        f"Volume compliance {k['volume_pct']} %, schedule compliance {k['schedule_pct']} %, "
        f"status {k['status']} (target {config.TARGET_PCT} %, major miss below {config.MAJOR_MISS_PCT} %)."
    )
    discussed = list(runtime.state.get("lines_discussed", []) or [])
    if line not in discussed:
        discussed.append(line)
    return Command(update={"lines_discussed": discussed,
                           "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]})


@tool
def get_plant_kpis(week: int) -> str:
    """Plan vs produced and both KPIs for the WHOLE plant and every line in one week (1-4)."""
    week = normalize_week(week)
    if week is None:
        return f"Unknown week. Valid weeks: {', '.join(map(str, kpis.weeks()))}."
    total = kpis.plant_week_totals(week)
    lines = [f"- {k['line']}: planned {k['planned']}, produced {k['produced']}, volume {k['volume_pct']} %, "
             f"schedule {k['schedule_pct']} %, {k['status']}" for k in kpis.week_kpis(week)]
    return (f"Plant week {week}: planned {total['planned']}, produced {total['produced']}, "
            f"volume {total['volume_pct']} %, schedule {total['schedule_pct']} %, "
            f"{total['lines_on_target']} of {total['lines_total']} lines on target.\n" + "\n".join(lines))


@tool
def get_daily_breakdown(line: str, week: int) -> str:
    """Plan vs produced per DAY and PRODUCT for one line and week. Negative gap = units missing."""
    error = _bad_input(line, week)
    return error or _table_text(kpis.daily_breakdown(normalize_line(line), normalize_week(week)))


@tool
def get_loss_buckets(line: str, week: int) -> str:
    """Lost units per cause (breakdown, changeover overrun, excess scrap, material shortage, unplanned rush orders),
    calculated by code from the logs. Use it to compare causes."""
    error = _bad_input(line, week)
    if error:
        return error
    buckets = kpis.loss_buckets(normalize_line(line), normalize_week(week))
    return "\n".join(f"- {cause}: {units} units" for cause, units in sorted(buckets.items(), key=lambda p: -p[1]))


# ---------------------------------------------------------------------------
# Log tools
# ---------------------------------------------------------------------------
def _log(name: str, line: str, week: int, columns: list[str]) -> str:
    error = _bad_input(line, week)
    if error:
        return error
    rows = kpis.table(name)
    rows = rows[(rows["line"] == normalize_line(line)) & (rows["week"] == normalize_week(week))]
    return _table_text(rows[columns])


@tool
def get_downtime(line: str, week: int) -> str:
    """Stops of one line in one week: changeovers, breakdowns, planned maintenance (minutes, machine, note).
    The changeover standard is 30 minutes."""
    return _log("downtime", line, week, ["weekday", "machine", "minutes", "reason", "note"])


@tool
def get_scrap(line: str, week: int) -> str:
    """Scrapped parts per day and product for one line and week. Normal scrap is up to 0.6 %."""
    return _log("scrap", line, week, ["weekday", "product", "scrap_qty"])


@tool
def get_material_shortages(line: str, week: int) -> str:
    """Missing components that stopped production for one line and week."""
    return _log("materials", line, week, ["weekday", "product", "material", "missing_units", "note"])


@tool
def get_demand_changes(line: str, week: int) -> str:
    """Late changes from sales (e.g. rush orders) for one line and week, and whether the plan was updated."""
    return _log("demand_changes", line, week, ["weekday", "product", "change_qty", "plan_updated", "note"])


# ---------------------------------------------------------------------------
# RAG tools (agentic RAG: the agent decides when and what to search)
# ---------------------------------------------------------------------------
@tool
def search_shift_reports(query: str, line: str = "", week: int = 0) -> str:
    """Search what shift leaders wrote, optionally only for one line and week.
    Use plain words, e.g. 'machine stopped', 'material missing', 'scrap', 'sales rush order'."""
    hits = get_knowledge_base().search(query, kind="shift_report",
                                       line=normalize_line(line) if line else None,
                                       week=normalize_week(week) if week else None)
    return format_hits_for_llm(hits)


@tool
def search_procedures(query: str) -> str:
    """Search plant procedures: KPI definitions, changeover SOP, shortage process, rush order policy,
    maintenance policy, scrap procedure. Use for rules and recommended corrective actions."""
    return format_hits_for_llm(get_knowledge_base().search(query, kind="procedure"))


# ---------------------------------------------------------------------------
# Memory tools
# ---------------------------------------------------------------------------
@tool
def get_known_patterns(line: str) -> str:
    """Recurring causes for a line that a human approved earlier (long-term memory)."""
    fixed = normalize_line(line)
    if fixed is None:
        return f"Unknown line '{line}'."
    facts = memory.get_facts(fixed)
    return "\n".join(f"- {f['fact']}" for f in facts) or "No approved patterns for this line yet."


@tool
def propose_memory(fact: str, line: str = "") -> str:
    """Propose a lasting fact about a line for future investigations. A human must approve it first."""
    fact_id = memory.propose_fact(fact.strip()[:300], normalize_line(line) if line else None)
    return ("This fact already exists." if fact_id is None
            else f"Proposed memory #{fact_id}. It waits for human approval on the Memory page.")


INVESTIGATION_TOOLS = [get_line_kpis, get_daily_breakdown, get_loss_buckets, get_downtime, get_scrap,
                       get_material_shortages, get_demand_changes, search_shift_reports, search_procedures,
                       get_known_patterns]
CHAT_TOOLS = INVESTIGATION_TOOLS + [get_plant_kpis, propose_memory]
