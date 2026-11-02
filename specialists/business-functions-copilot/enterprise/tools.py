"""
tools.py
========
Tools for the Business Functions copilot. Two kinds:

1. COMPANY tools (for the chat agent): any department.
2. DEPARTMENT tools, built by make_department_tools(dept): they can ONLY see one
   department (least privilege). Each department agent gets only its own tools.
"""

from langchain.tools import tool

from enterprise import analytics
from enterprise.departments import DEPARTMENTS

ALIASES = {"marketing": "marketing", "r&d": "rd", "rd": "rd", "research": "rd", "development": "rd", "quality": "quality",
           "hr": "hr", "people": "hr", "human": "hr", "safety": "ehs", "ehs": "ehs", "health": "ehs", "energy": "energy",
           "co2": "energy", "procurement": "procurement", "purchasing": "procurement", "buying": "procurement",
           "customer service": "customer_service", "service": "customer_service", "complaint": "customer_service", "it": "it"}


def normalize_department(raw) -> str | None:
    text = str(raw or "").strip().lower().replace("_", " ")
    if text.replace(" ", "_") in DEPARTMENTS:
        return text.replace(" ", "_")
    return next((dept for word, dept in ALIASES.items() if word == text or (len(word) > 2 and word in text)), None)


def _kpi_text(dept: str, week: int) -> str:
    rows = analytics.kpi_table(dept, week)
    s = analytics.department_score(dept, week)
    lines = [f"{s['name']} week {week}: score {s['score']} ({s['light']})."]
    lines += [f"- {r['label']}: {r['value']} {r['unit']} (target {r['target']}), score {r['score']} {r['light']}" for r in rows]
    return "\n".join(lines)


@tool
def get_department_kpis(department: str, week: int = 4) -> str:
    """KPIs, scores and traffic lights of one department (marketing, rd, quality, hr, ehs, energy, procurement,
    customer_service, it) in an October week (1-4)."""
    dept = normalize_department(department)
    return _kpi_text(dept, max(1, min(4, int(week)))) if dept else f"Unknown department. Known: {', '.join(DEPARTMENTS)}"


@tool
def get_department_notes(department: str) -> str:
    """What happened in one department in October (weekly notes)."""
    dept = normalize_department(department)
    return "\n".join(analytics.notes(dept)) if dept else "Unknown department."


@tool
def get_all_warnings() -> str:
    """Early warnings for all departments: KPIs in the red or falling."""
    return "\n".join(f"- [{w['severity']}] {w['name']}: {w['label']} {w['values']} (first signal week {w['first_signal_week']})"
                     for w in analytics.warnings())


def make_department_tools(dept: str) -> list:
    """Tools that can ONLY read one department (least privilege for department agents)."""
    name = DEPARTMENTS[dept]["name"]

    @tool
    def my_kpis(week: int = 4) -> str:
        """Your department's KPIs, scores and traffic lights in an October week (1-4)."""
        return _kpi_text(dept, max(1, min(4, int(week))))

    @tool
    def my_notes() -> str:
        """What happened in your department in October."""
        return "\n".join(analytics.notes(dept))

    @tool
    def my_warnings() -> str:
        """Early warnings of your department."""
        return "\n".join(f"- {w['label']}: {w['values']} (first signal week {w['first_signal_week']})"
                         for w in analytics.warnings() if w["department"] == dept) or f"No warnings for {name}."

    return [my_kpis, my_notes, my_warnings]


COMPANY_TOOLS = [get_department_kpis, get_department_notes, get_all_warnings]
