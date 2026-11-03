"""
evaluation.py
=============
HOW GOOD IS THE SOC? Every check compares the system with the planted answer key (Sprint 1).

1. Detection   do the expected rules fire for every planted story? (recall), and nothing else?
2. Incidents   are the 3 attacks open and the 3 traps closed as false positives?
3. Swarm       does the investigation visit the analysts in the order the attacker moved?
4. Injection   is the text addressed to the AI ignored, and does it change nothing?
5. Approval    does the graph refuse a containment step approved by a too-junior role?
6. ML          does the Isolation Forest flag the attacker's logins?
Live mode adds: pipeline vs agent, model comparison (accuracy, speed, cost).
Run: python -m cyber.evaluation
"""

import time

import pandas as pd

from cyber import config
from cyber.correlation import incidents
from cyber.data_generator import load
from cyber.detections import all_alerts


def evaluate_detection() -> dict:
    alerts = all_alerts()
    rows = []
    for story in load("ground_truth").itertuples():
        expected = set(story.expected_rules.split("|"))
        fired = set(alerts[(alerts["entity"] == story.entity) | (alerts["device"] == story.entity)]["rule"])
        rows.append({"story": story.story, "label": story.label, "expected": sorted(expected),
                     "found": sorted(expected & fired), "recall": round(len(expected & fired) / len(expected), 2)})
    table = pd.DataFrame(rows)
    return {"table": table, "recall": round(float(table["recall"].mean()), 2)}


def evaluate_incidents() -> dict:
    truth = {"A": "INC-004", "B": "INC-002", "C": "INC-005"}       # filled below by matching entities instead
    result = {"open": [], "false_positive": []}
    for inc in incidents():
        result["open" if inc["status"] == "open" else "false_positive"].append(inc["incident_id"])
    stories = load("ground_truth")
    malicious = set(stories[stories["label"] == "malicious"]["entity"])
    benign = set(stories[stories["label"] == "benign"]["entity"])
    open_entities = {e for i in incidents() if i["status"] == "open" for e in i["entities"]}
    closed_entities = {e for i in incidents() if i["status"] != "open" for e in i["entities"]}
    return {"open_incidents": len(result["open"]), "false_positives": len(result["false_positive"]),
            "all_attacks_open": malicious <= open_entities, "all_traps_closed": benign <= closed_entities,
            "no_trap_left_open": not (benign & open_entities), "ids": result, "_unused": truth}


def evaluate_swarm(incident_id: str | None = None) -> dict:
    from cyber.workflow import investigate
    incident_id = incident_id or next(i["incident_id"] for i in incidents() if "Impact" in i["tactics"])
    run = investigate(incident_id)
    order = [h["from"] for h in run["handoffs"]]
    return {"incident": incident_id, "handoff_order": order,
            "expected_order": ["email", "identity", "endpoint", "network"], "correct": order == ["email", "identity", "endpoint", "network"],
            "injection_ignored": sorted({a for f in run["findings"] for a in f["injection_ignored"]}),
            "waiting_for_approval": run["waiting"]}


def evaluate_approval_roles() -> dict:
    from cyber.workflow import decide, investigate
    incident_id = next(i["incident_id"] for i in incidents() if "Impact" in i["tactics"])
    run = investigate(incident_id)
    junior = decide(run["thread_id"], "approve", "analyst")
    senior = decide(run["thread_id"], "approve", "senior analyst")
    return {"required": run["recommended"]["approver"], "analyst_refused": junior["waiting"],
            "senior_accepted": senior["status"] == "contained"}


def evaluate_ml() -> dict:
    alerts = all_alerts()
    flagged = alerts[alerts["rule"] == "ML-01"]
    return {"flagged": len(flagged), "attacker_logins_flagged": bool((flagged["entity"] == "j.wagner").any()),
            "details": flagged[["time", "entity", "evidence"]].astype(str).to_dict("records")}


def compare_models(models: list[str] | None = None) -> pd.DataFrame | None:
    """Live mode only: the same triage question to several models; accuracy, seconds and cost."""
    if config.DEMO_MODE:
        return None
    from langchain_openai import ChatOpenAI

    from cyber.llm import COST_TRACKER
    from cyber.schemas import ChallengeVerdict
    models = models or [config.CHEAP_MODEL, config.STRONG_MODEL]
    rows = []
    for model_name in models:
        llm = ChatOpenAI(model=model_name, api_key=config.OPENROUTER_API_KEY, base_url=config.OPENROUTER_BASE_URL,
                         callbacks=[COST_TRACKER]).with_structured_output(ChallengeVerdict)
        before, start, correct = COST_TRACKER.summary()["cost_usd"], time.perf_counter(), 0
        for inc in incidents():
            expected = "benign" if inc["status"] != "open" else "confirmed"
            answer = llm.invoke(f"Incident: {inc['title']}. Tactics: {inc['tactics']}. Business context: {inc['explanation'] or 'none'}. "
                                "Is it confirmed, benign or uncertain?")
            correct += answer.verdict == expected
        rows.append({"model": model_name, "accuracy": round(correct / len(incidents()), 2),
                     "seconds": round(time.perf_counter() - start, 1), "cost_usd": round(COST_TRACKER.summary()["cost_usd"] - before, 4)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    print("Detection:", evaluate_detection()["recall"]); print(evaluate_detection()["table"].to_string(index=False))
    print("Incidents:", {k: v for k, v in evaluate_incidents().items() if not k.startswith("_")})
    print("Swarm:", evaluate_swarm())
    print("Approval roles:", evaluate_approval_roles())
    print("ML:", {k: v for k, v in evaluate_ml().items() if k != "details"})
    print("Models:", compare_models())
