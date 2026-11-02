"""
tools.py
========
Tools for the agents (Sprint 2 Part 4: focused, single-purpose tools).

OUTBOUND tools  -> customer OTIF, failed lines, order timeline, production events
INBOUND tools   -> supplier scorecard, failed receipts, contract terms
SHARED tools    -> note search, policy/contract search, memory

- Read-only, except `propose_memory` (creates a PENDING fact a human must approve).
- `get_customer_otif` and `get_supplier_scorecard` use ToolRuntime + Command to
  remember which partners were discussed (Sprint 3 Part 2: state).
- Input repair: "becker" -> "Becker", "kontakt" -> "Kontakt GmbH", "W3" -> 3.
- All numbers come from kpis.py. The LLM only reads them.
"""

import re
from dataclasses import dataclass

from langchain.agents import AgentState
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from otif import config, kpis, memory
from otif.knowledge_base import format_hits_for_llm, get_knowledge_base


@dataclass
class OtifContext:
    """CONTEXT: fixed during a run, the LLM cannot change it."""

    plant_name: str = config.PLANT_NAME
    user_role: str = "supply chain planner"


class OtifState(AgentState):
    """STATE: saved per thread (AgentState already holds `messages`)."""

    partners_discussed: list[str]


# ---------------------------------------------------------------------------
# Input repair
# ---------------------------------------------------------------------------
def _match(raw, options: list[str]) -> str | None:
    text = str(raw or "").strip().lower()
    for option in options:
        if text and (option.lower() == text or option.lower().startswith(text) or text.startswith(option.lower().split()[0])):
            return option
    return None


def normalize_customer(raw) -> str | None:
    return _match(raw, kpis.customers())


def normalize_supplier(raw) -> str | None:
    return _match(raw, kpis.suppliers())


def normalize_week(raw) -> int | None:
    found = re.search(r"(\d+)", str(raw or ""))
    week = int(found.group(1)) if found else None
    return week if week in kpis.weeks() else None


def _frame_text(frame) -> str:
    return "No rows." if frame.empty else frame.to_string(index=False)


def _remember_partner(runtime, partner: str, text: str) -> Command:
    discussed = list(runtime.state.get("partners_discussed", []) or [])
    if partner not in discussed:
        discussed.append(partner)
    return Command(update={"partners_discussed": discussed,
                           "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]})


def _error(runtime, text: str) -> Command:
    return Command(update={"messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]})


# ===========================================================================
# OUTBOUND
# ===========================================================================
@tool
def get_customer_otif(customer: str, week: int, runtime: ToolRuntime[OtifContext, OtifState]) -> Command:
    """OTIF, on-time % and in-full % for ONE customer (Hartmann, Becker, Schulz, Weber, Fischer) in one week (1-4)."""
    name, wk = normalize_customer(customer), normalize_week(week)
    if name is None or wk is None:
        return _error(runtime, f"Unknown customer or week. Customers: {', '.join(kpis.customers())}. Weeks: 1-4.")
    c = kpis.customer_week(name, wk)
    text = (f"{name} ({'key customer' if c['key_customer'] else 'customer'}), week {wk}: {c['lines']} lines, "
            f"{c['failed_lines']} failed. OTIF {c['otif_pct']} %, on time {c['on_time_pct']} %, in full {c['in_full_pct']} %. "
            f"Units ordered {c['units_ordered']}, delivered {c['units_delivered']}. Status: {c['status']} "
            f"(target {config.CUSTOMER_TARGET_PCT} %, key customers escalate below {config.KEY_CUSTOMER_ESCALATION_PCT} %).")
    return _remember_partner(runtime, name, text)


@tool
def get_outbound_week(week: int) -> str:
    """OTIF of ALL customers together and per customer for one week (1-4)."""
    wk = normalize_week(week)
    if wk is None:
        return "Unknown week. Weeks: 1-4."
    t = kpis.outbound_week_totals(wk)
    lines = [f"- {c['customer']}: OTIF {c['otif_pct']} %, {c['status']}" for c in kpis.outbound_week(wk)]
    return (f"Week {wk}, all customers: {t['lines']} lines, OTIF {t['otif_pct']} %, on time {t['on_time_pct']} %, "
            f"in full {t['in_full_pct']} %, {t['customers_on_target']} of {t['customers_total']} customers on target.\n"
            + "\n".join(lines))


@tool
def get_failed_lines(customer: str, week: int) -> str:
    """Every failed order line of a customer in a week, with days late, quantities and the stage-based cause."""
    name, wk = normalize_customer(customer), normalize_week(week)
    if name is None or wk is None:
        return "Unknown customer or week."
    return _frame_text(kpis.failed_outbound_lines(name, wk))


@tool
def get_outbound_cause_counts(customer: str, week: int) -> str:
    """Number of failed lines per cause (late_production, warehouse_delay, carrier_delay, stock_out, picking_error)."""
    name, wk = normalize_customer(customer), normalize_week(week)
    if name is None or wk is None:
        return "Unknown customer or week."
    return "\n".join(f"- {c}: {n} lines" for c, n in kpis.outbound_cause_counts(name, wk).items())


@tool
def get_order_timeline(line_id: str) -> str:
    """The journey of one order line (e.g. SO-0123): promised, ready, shipped and delivered business days, quantities."""
    found = kpis.order_timeline(line_id.strip().upper())
    if found is None:
        return f"Unknown order line '{line_id}'."
    keys = ["line_id", "customer", "product", "order_qty", "delivered_qty", "original_promised_day", "promised_day",
            "ready_day", "shipped_day", "delivered_day", "stock_available", "carrier", "cause"]
    return "\n".join(f"{k}: {found[k]}" for k in keys) + "\n(Normal plan: ready 2 days and shipped 1 day before the promise.)"


@tool
def get_production_events(product: str, week: int) -> str:
    """Production problems for a product in a week (breakdowns, material shortages, rush orders)."""
    events = kpis.table("production_events")
    events = events[(events["product"].str.upper() == product.strip().upper()) & (events["week"] == normalize_week(week))]
    return _frame_text(events[["week", "product", "event", "note"]]) if not events.empty else "No production events."


# ===========================================================================
# INBOUND
# ===========================================================================
@tool
def get_supplier_scorecard(supplier: str, runtime: ToolRuntime[OtifContext, OtifState]) -> Command:
    """Monthly OTIF, on-time %, in-full %, average days late, penalty (EUR) and escalation level for one supplier
    (Kontakt GmbH, Lager AG, Folien KG, Stahl Nord)."""
    name = normalize_supplier(supplier)
    if name is None:
        return _error(runtime, f"Unknown supplier. Suppliers: {', '.join(kpis.suppliers())}.")
    s = kpis.supplier_scorecard(name)
    text = (f"{name}, {s['period']}: {s['deliveries']} deliveries, {s['failed_deliveries']} failed. "
            f"OTIF {s['otif_pct']} %, on time {s['on_time_pct']} %, in full {s['in_full_pct']} %, "
            f"average {s['avg_days_late']} days late when late. Penalty according to contract: {s['penalty_eur']:.2f} EUR. "
            f"Level: {s['level']} (target {config.SUPPLIER_TARGET_PCT} %, formal warning below {config.SUPPLIER_WARNING_PCT} %).")
    return _remember_partner(runtime, name, text)


@tool
def get_failed_receipts(supplier: str) -> str:
    """Every failed delivery of a supplier this month: due, shipped and received days, quantities, cause, penalty."""
    name = normalize_supplier(supplier)
    return _frame_text(kpis.failed_receipts(name)) if name else "Unknown supplier."


@tool
def get_inbound_cause_counts(supplier: str) -> str:
    """Number of failed deliveries per cause (late_dispatch, transport_delay, supplier_shortage, quality_rejection)."""
    name = normalize_supplier(supplier)
    if name is None:
        return "Unknown supplier."
    return "\n".join(f"- {c}: {n} deliveries" for c, n in kpis.inbound_cause_counts(name).items())


@tool
def get_supplier_terms(supplier: str) -> str:
    """Contract terms in numbers: transit days, penalty % per late day, cap, shortfall penalty, OTIF target."""
    name = normalize_supplier(supplier)
    return str(kpis.supplier_terms(name)) if name else "Unknown supplier."


# ===========================================================================
# SHARED
# ===========================================================================
@tool
def search_notes(query: str, partner: str = "", week: int = 0) -> str:
    """Search notes from warehouse, carriers, planning, customers and suppliers. Optionally filter by partner
    (customer or supplier name) and week. Use plain words like 'late truck', 'shelf empty', 'backorder'."""
    name = normalize_customer(partner) or normalize_supplier(partner) if partner else None
    return format_hits_for_llm(get_knowledge_base().search(query, kind="note", partner=name,
                                                           week=normalize_week(week) if week else None))


@tool
def search_policies(query: str) -> str:
    """Search OTIF rules, customer service, warehouse and carrier policies, supplier management and supplier contracts
    (penalties, escalation, corrective actions)."""
    kb = get_knowledge_base()
    hits = kb.search(query, k=3, kind="policy") + kb.search(query, k=2, kind="contract")
    return format_hits_for_llm(hits)


@tool
def get_known_patterns(partner: str) -> str:
    """Recurring problems for a customer or supplier that a human approved earlier (long-term memory)."""
    name = normalize_customer(partner) or normalize_supplier(partner)
    if name is None:
        return "Unknown partner."
    return "\n".join(f"- {f['fact']}" for f in memory.get_facts(name)) or "No approved patterns yet."


@tool
def propose_memory(fact: str, partner: str = "") -> str:
    """Propose a lasting fact about a customer or supplier. A human must approve it first."""
    name = (normalize_customer(partner) or normalize_supplier(partner)) if partner else None
    fact_id = memory.propose_fact(fact.strip()[:300], name)
    return "This fact already exists." if fact_id is None else f"Proposed memory #{fact_id}, waiting for approval."


OUTBOUND_TOOLS = [get_customer_otif, get_failed_lines, get_outbound_cause_counts, get_order_timeline,
                  get_production_events, get_supplier_scorecard, search_notes, search_policies, get_known_patterns]
INBOUND_TOOLS = [get_supplier_scorecard, get_failed_receipts, get_inbound_cause_counts, get_supplier_terms,
                 search_notes, search_policies, get_known_patterns]
CHAT_TOOLS = list({t.name: t for t in OUTBOUND_TOOLS + INBOUND_TOOLS + [get_outbound_week, propose_memory]}.values())
