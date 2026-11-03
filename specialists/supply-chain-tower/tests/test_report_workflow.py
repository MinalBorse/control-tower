"""The evidence-linked report, the swarm, the challenger and approval by cost."""

from scrt.cases import cases
from scrt.memory_store import similar
from scrt.report import audit, draft_report
from scrt.workflow import decide, investigate


def _case(word):
    return next(c["case_id"] for c in cases() if word in c["title"])


def test_report_passes_and_tampering_fails():
    assert all(r["ok"] for r in audit(draft_report()))
    bad = {**draft_report()[0], "text": "Formosa Microparts can recover in 99 days."}
    assert not audit([bad])[0]["ok"]
    assert not audit([{"text": "Something.", "citation": "resilience:S99"}])[0]["ok"]


def test_traps_closed_by_the_challenger():
    for word in ["Kontakt Systems", "Fire reported", "recalls bearing"]:
        assert investigate(_case(word))["status"] == "closed"


def test_typhoon_needs_head_of_purchasing():
    run = investigate(_case("Typhoon"))
    assert run["recommended"]["approver"] == "head of purchasing"
    assert decide(run["thread_id"], "approve", "buyer")["waiting"]                       # too junior: waits again
    assert decide(run["thread_id"], "approve", "head of purchasing")["status"] == "approved"


def test_sanctions_action_is_mandatory():
    run = investigate(_case("sanctions"))
    assert run["recommended"]["mandatory"] and "Ural" in run["recommended"]["action"]


def test_swarm_visits_esg_and_compliance_for_the_tin_case():
    path = [h["from"] for h in investigate(_case("forced labour"))["handoffs"]]
    assert path[0] == "news" and "esg" in path


def test_memory_finds_similar_disruptions():
    assert "port" in similar("storm closed the harbour, chips late", k=1)[0]["text"]
