"""
report.py
=========
THE EVIDENCE-LINKED REPORT and its AUDITOR.

Every sentence carries a CITATION "table:row" (e.g. resilience:S11). The AUDITOR re-computes the
cited row and checks that every number in the sentence really appears there. A sentence that
cites nothing, cites a row that does not exist, or contains a number that is not in the row,
FAILS the audit. That is the challenger pattern applied to a document.

WHY? Sustainability and risk reports are checked by auditors and regulators. "Where does this
number come from?" must always have an answer. An LLM may write the sentences (live mode), but
the auditor is code, so an invented number cannot slip into the report.
"""

import re

from scrt.esg import energy_switch_effect, lksg_assessment, scope3
from scrt.network import resilience
from scrt.risk_scores import supplier_scores


def _row(citation: str) -> dict | None:
    """Re-compute the cited row. Returns a dict of its values, or None if it does not exist."""
    try:
        table, key = citation.split(":")
        if table == "resilience":
            return resilience(key)
        if table == "scope3":
            return scope3().set_index("supplier_id").loc[key].to_dict()
        if table == "switch":
            return energy_switch_effect(key)
        if table == "lksg":
            return lksg_assessment().set_index("supplier_id").loc[key].to_dict()
        if table == "scores":
            return supplier_scores().set_index("supplier_id").loc[key].to_dict()
    except (KeyError, ValueError):
        return None
    return None


def _numbers(text: str) -> list[float]:
    return [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*\.?\d*", text)]


def draft_report() -> list[dict]:
    """The report as sentences with citations (demo: templates; live mode could let an LLM phrase them)."""
    r = resilience("S11")
    e = energy_switch_effect("S03")
    p = scope3().set_index("supplier_id").loc["S14"]
    lk = lksg_assessment().set_index("supplier_id").loc["S21"]
    lager = supplier_scores().set_index("supplier_id").loc["S02"]
    return [
        {"text": f"Formosa Microparts can recover in {r['ttr_days']} days, but our C-12 stock lasts only {r['tts_days']} days, "
                 f"a gap of {r['gap_days']} days with {r['revenue_at_risk_eur']:,} EUR of revenue at risk.", "citation": "resilience:S11"},
        {"text": f"Lager AG has the highest supplier risk score, {lager['overall']}.", "citation": "scores:S02"},
        {"text": f"Folien KG's emissions rose from {e['tco2_before']} to {e['tco2_after']} tonnes of CO2 after its switch to coal.",
         "citation": "switch:S03"},
        {"text": f"PolyChem's reported energy gives {p['tco2_reported']} tonnes of CO2; if the unit is MWh it is {p['tco2_if_mwh']} tonnes, "
                 "so the figure is held back until the supplier confirms.", "citation": "scope3:S14"},
        {"text": f"Bangka Tin Works is a high LkSG risk (score {int(lk['score'])}) and an independent audit is required.",
         "citation": "lksg:S21"},
    ]


def audit(sentences: list[dict]) -> list[dict]:
    """Check every sentence against its cited row."""
    results = []
    for s in sentences:
        row = _row(s.get("citation", ""))
        if row is None:
            results.append({**s, "ok": False, "problem": "citation missing or row not found"})
            continue
        allowed = set()
        for value in row.values():
            try:
                allowed.add(round(abs(float(value)), 1))
            except (TypeError, ValueError):
                for n in _numbers(str(value)):
                    allowed.add(round(n, 1))
        missing = [n for n in _numbers(s["text"]) if round(n, 1) not in allowed and n not in (2, 3)]   # ignore "CO2", "Scope 3"
        results.append({**s, "ok": not missing, "problem": f"numbers not in the cited row: {missing}" if missing else ""})
    return results
