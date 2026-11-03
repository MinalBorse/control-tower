"""
cases.py
========
RISK CASES: every news item and every ESG data check becomes a CANDIDATE case.
The challenger (workflow.py) then closes the ones that are not real (traps).
WHY candidates for everything? So the challenger is really tested: the 4 traps arrive as cases
and must be closed with a reason, exactly like false positives in a security operations center.
"""

from functools import lru_cache

from scrt.data_generator import load
from scrt.esg import scope3
from scrt.verification import verified_news

TOPIC_ANALYST = {"weather": "logistics", "financial": "financial", "esg": "esg", "sanctions": "compliance",
                 "strike": "logistics", "fire": "logistics", "quality": "logistics", "emissions": "esg", "unit": "esg"}


@lru_cache(maxsize=1)
def _cases_cached() -> tuple:
    cases, seen = [], set()
    for item in verified_news().itertuples():
        key = (item.suppliers, item.topic)
        if item.status == "verified" and key in seen:
            continue                                              # two articles about the same event = one case
        seen.add(key)
        cases.append({"case_id": f"CASE-{len(cases) + 1:02d}", "source": item.news_id, "topic": item.topic,
                      "supplier_id": item.suppliers.split("|")[0] if item.suppliers else "", "title": item.title,
                      "verification": item.status, "evidence": item.evidence})
    for row in scope3().itertuples():
        if not row.plausible:
            cases.append({"case_id": f"CASE-{len(cases) + 1:02d}", "source": "emissions", "topic": "unit",
                          "supplier_id": row.supplier_id, "title": f"Implausible energy data from {row.name}",
                          "verification": "data check", "evidence": row.audit_note})
    switched = load("emissions").query("source_changed != ''")
    for row in switched.itertuples():
        cases.append({"case_id": f"CASE-{len(cases) + 1:02d}", "source": "emissions", "topic": "emissions",
                      "supplier_id": row.supplier_id, "title": "Supplier switched to coal power",
                      "verification": "data check", "evidence": f"energy source changed in {row.source_changed}"})
    return (cases,)


def cases() -> list[dict]:
    return [dict(c) for c in _cases_cached()[0]]


def case(case_id: str) -> dict:
    return next(c for c in cases() if c["case_id"] == case_id)
