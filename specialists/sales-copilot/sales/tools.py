"""
tools.py
========
Tools for the agents (Sprint 2 Part 4: focused, single-purpose tools).

VARIANCE tools  -> customer variance with PVM, product lines, trend, month overview
FORECAST tools  -> rep accuracy, errors per customer, product accuracy
SHARED tools    -> CRM note search, policy search, memory

- Read-only, except `propose_memory` (creates a PENDING fact a human must approve).
- `get_customer_variance` and `get_rep_accuracy` use ToolRuntime + Command to remember
  which customers and reps were discussed (Sprint 3 Part 2: state).
- Input repair: "fischer" -> "Fischer", "kruger" -> "Krüger", "Oct" / "october" / "10" -> 10.
- All numbers come from analytics.py. The LLM only reads them.
"""

import re
from dataclasses import dataclass

from langchain.agents import AgentState
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from sales import analytics, config, memory
from sales.knowledge_base import format_hits_for_llm, get_knowledge_base


@dataclass
class SalesContext:
    """CONTEXT: fixed during a run, the LLM cannot change it."""

    company: str = config.PLANT_NAME
    user_role: str = "sales controller"


class SalesState(AgentState):
    """STATE: saved per thread (AgentState already holds `messages`)."""

    topics_discussed: list[str]


# ---------------------------------------------------------------------------
# Input repair
# ---------------------------------------------------------------------------
def _plain(text: str) -> str:
    return str(text or "").strip().lower().replace("ü", "u").replace("ue", "u")


def _match(raw, options: list[str]) -> str | None:
    text = _plain(raw)
    for option in options:
        if text and _plain(option).startswith(text[:4]) and text.startswith(_plain(option)[: min(4, len(text))]):
            return option
    return None


def normalize_customer(raw) -> str | None:
    return _match(raw, analytics.customers())


def normalize_rep(raw) -> str | None:
    return _match(raw, analytics.reps())


def normalize_month(raw) -> int | None:
    text = str(raw or "").strip().lower()
    for number, name in enumerate(config.MONTH_NAMES, start=1):
        if text.startswith(name.lower()):
            return number if number in analytics.months() else None
    found = re.search(r"(\d+)", text)
    month = int(found.group(1)) if found else None
    return month if month in analytics.months() else None


def _text(frame) -> str:
    return "No rows." if frame.empty else frame.to_string(index=False)


def _with_topic(runtime, topic: str, text: str) -> Command:
    topics = list(runtime.state.get("topics_discussed", []) or [])
    if topic not in topics:
        topics.append(topic)
    return Command(update={"topics_discussed": topics, "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]})


def _error(runtime, text: str) -> Command:
    return Command(update={"messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]})


# ===========================================================================
# VARIANCE
# ===========================================================================
@tool
def get_customer_variance(customer: str, month: str, runtime: ToolRuntime[SalesContext, SalesState]) -> Command:
    """Revenue of ONE customer in ONE month (Jan-Oct 2026): actual vs budget vs last year, and the
    price, volume and mix effects in EUR. Customers: Hartmann, Becker, Krüger, Schulz, Lenz, Vogel, Weber, Fischer."""
    name, m = normalize_customer(customer), normalize_month(month)
    if name is None or m is None:
        return _error(runtime, f"Unknown customer or month. Customers: {', '.join(analytics.customers())}. Months: Jan-Oct.")
    v = analytics.customer_variance(name, m)
    text = (f"{name} ({v['region']}, rep {v['rep']}), {v['month_name']} 2026: actual {v['actual_rev']:,.0f} EUR, "
            f"budget {v['budget_rev']:,.0f} EUR ({v['var_eur']:+,.0f} EUR, {v['var_pct']:+.1f} %), last year "
            f"{v['ly_rev']:,.0f} EUR ({v['var_ly_pct']:+.1f} %). Effects vs budget: price {v['price_effect']:+,.0f} EUR, "
            f"volume {v['volume_effect']:+,.0f} EUR, mix {v['mix_effect']:+,.0f} EUR. Status: {v['status']}.")
    return _with_topic(runtime, name, text)


@tool
def get_product_lines(customer: str, month: str) -> str:
    """Per product for one customer and month: budget vs actual quantity and price, price gap %, price effect."""
    name, m = normalize_customer(customer), normalize_month(month)
    return _text(analytics.product_lines(name, m)) if name and m else "Unknown customer or month."


@tool
def get_customer_trend(customer: str) -> str:
    """Variance % vs budget of one customer for every month Jan-Oct (one-off or trend?)."""
    name = normalize_customer(customer)
    return _text(analytics.customer_trend(name)) if name else "Unknown customer."


@tool
def get_month_overview(month: str) -> str:
    """Whole company and every customer for one month: actual vs budget and the PVM effects."""
    m = normalize_month(month)
    if m is None:
        return "Unknown month. Months: Jan-Oct."
    t = analytics.month_total(m)
    rows = [f"- {c['customer']}: {c['var_eur']:+,.0f} EUR ({c['var_pct']:+.1f} %), {c['status']}" for c in analytics.month_customers(m)]
    return (f"{t['month_name']} total: actual {t['actual_rev']:,.0f} EUR vs budget {t['budget_rev']:,.0f} EUR "
            f"({t['var_pct']:+.1f} %), vs last year {t['var_ly_pct']:+.1f} %. Price {t['price_effect']:+,.0f}, "
            f"volume {t['volume_effect']:+,.0f}, mix {t['mix_effect']:+,.0f} EUR.\n" + "\n".join(rows))


# ===========================================================================
# FORECAST
# ===========================================================================
@tool
def get_rep_accuracy(rep: str, runtime: ToolRuntime[SalesContext, SalesState]) -> Command:
    """Forecast accuracy of one sales rep (Anna, Ben, Clara) over Jan-Oct: WAPE, MAPE, bias, pattern, correction factor."""
    name = normalize_rep(rep)
    if name is None:
        return _error(runtime, "Unknown rep. Reps: Anna, Ben, Clara.")
    a = analytics.rep_accuracy(name)
    text = (f"{name} ({a['region']}): forecast {a['forecast_units']:,} units vs actual {a['actual_units']:,}. "
            f"WAPE {a['wape_pct']} %, MAPE {a['mape_pct']} %, bias {a['bias_pct']:+.1f} % (positive = too optimistic), "
            f"accuracy {a['accuracy_pct']} %. Pattern by the rules: {a['pattern']}. "
            f"Correction factor (last {config.CORRECTION_MONTHS} months): {a['correction_factor']}.")
    return _with_topic(runtime, name, text)


@tool
def get_rep_errors_by_customer(rep: str) -> str:
    """WAPE and bias of one rep per customer: is the problem everywhere or with one customer?"""
    name = normalize_rep(rep)
    return _text(analytics.rep_errors_by_customer(name)) if name else "Unknown rep."


@tool
def get_product_accuracy() -> str:
    """WAPE and bias per product over all reps and months."""
    return _text(analytics.accuracy_by("product"))


# ===========================================================================
# SHARED
# ===========================================================================
@tool
def search_crm_notes(query: str, partner: str = "", month: str = "") -> str:
    """Search what sales people wrote in the CRM. Optionally filter by customer or rep name and by month."""
    name = (normalize_customer(partner) or normalize_rep(partner)) if partner else None
    hits = get_knowledge_base().search(query, kind="note", partner=name, month=normalize_month(month) if month else None)
    return format_hits_for_llm(hits)


@tool
def search_policies(query: str) -> str:
    """Search the discount policy, commentary guideline, forecasting guideline and budget assumptions."""
    return format_hits_for_llm(get_knowledge_base().search(query, kind="policy"))


@tool
def get_known_patterns(name: str) -> str:
    """Recurring problems for a customer or rep that a human approved earlier (long-term memory)."""
    partner = normalize_customer(name) or normalize_rep(name)
    if partner is None:
        return "Unknown customer or rep."
    return "\n".join(f"- {f['fact']}" for f in memory.get_facts(partner)) or "No approved patterns yet."


@tool
def propose_memory(fact: str, name: str = "") -> str:
    """Propose a lasting fact about a customer or rep. A human must approve it first."""
    partner = (normalize_customer(name) or normalize_rep(name)) if name else None
    fact_id = memory.propose_fact(fact.strip()[:300], partner)
    return "This fact already exists." if fact_id is None else f"Proposed memory #{fact_id}, waiting for approval."


VARIANCE_TOOLS = [get_customer_variance, get_product_lines, get_customer_trend, search_crm_notes,
                  search_policies, get_known_patterns]
FORECAST_TOOLS = [get_rep_accuracy, get_rep_errors_by_customer, get_product_accuracy, search_crm_notes,
                  search_policies, get_known_patterns]
CHAT_TOOLS = list({t.name: t for t in VARIANCE_TOOLS + FORECAST_TOOLS + [get_month_overview, propose_memory]}.values())
