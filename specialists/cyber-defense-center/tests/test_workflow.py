"""The swarm investigation graph."""

from cyber import evaluation
from cyber.correlation import incidents
from cyber.incident_memory import similar
from cyber.workflow import decide, investigate


def _incident(area=None, status="open"):
    return next(i["incident_id"] for i in incidents() if i["status"] == status and (area is None or area in i["areas"]))


def test_swarm_follows_the_attacker():
    result = evaluation.evaluate_swarm()
    assert result["correct"] and result["waiting_for_approval"]


def test_injection_is_ignored_and_changes_nothing():
    result = evaluation.evaluate_swarm()
    assert result["injection_ignored"] and result["waiting_for_approval"]      # still open, still waiting for a human


def test_too_junior_role_is_refused():
    result = evaluation.evaluate_approval_roles()
    assert result["required"] == "senior analyst" and result["analyst_refused"] and result["senior_accepted"]


def test_trap_is_closed_and_remembered():
    run = investigate(_incident(status="false_positive"))
    assert run["status"] == "closed_false_positive"
    assert any("False positive" in h["text"] for h in similar("false positive business context", k=5))


def test_rejection_keeps_the_case_open():
    run = investigate(_incident("data_protection"))
    assert decide(run["thread_id"], "reject", "CISO")["status"] == "rejected"


def test_similar_cases_found_by_meaning():
    assert similar("fake invoice mail and a login from abroad", k=1)[0]["key"].startswith("past-")
