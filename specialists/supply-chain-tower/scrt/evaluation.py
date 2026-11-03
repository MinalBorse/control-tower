"""
evaluation.py
=============
Every check against the answer key (ground_truth). Run: python -m scrt.evaluation
"""

from scrt.cases import cases
from scrt.data_generator import load
from scrt.esg import scope3
from scrt.optimizer import frontier
from scrt.report import audit, draft_report
from scrt.risk_scores import supplier_scores
from scrt.verification import hazard_exposure, verified_news


def evaluate_risks() -> dict:
    truth = load("ground_truth")
    risky = truth[truth["label"] == "risk"]
    scores = supplier_scores().set_index("supplier_id")
    flagged = {sid for sid in risky["subject"] if scores.loc[sid, "overall"] >= 35}
    return {"expected": len(risky), "flagged": len(flagged), "recall": round(len(flagged) / len(risky), 2), "missed": sorted(set(risky["subject"]) - flagged)}


def evaluate_traps() -> dict:
    news = verified_news().set_index("news_id")
    exposure = hazard_exposure().set_index("hazard_id")
    return {"T1 name-alike rejected": news.loc["N07", "status"] == "not our supplier",
            "T2 single blog unconfirmed": news.loc["N08", "status"] == "unconfirmed",
            "T3 far flood not exposed": not exposure.loc["H02", "exposed"],
            "T4 old news stale": news.loc["N09", "status"] == "stale"}


def evaluate_data_audit() -> dict:
    table = scope3()
    return {"unit_error_caught": not table.set_index("supplier_id").loc["S14", "plausible"],
            "false_flags": int((~table["plausible"]).sum()) - 1}


def evaluate_report() -> dict:
    results = audit(draft_report())
    tampered = audit([{**draft_report()[0], "text": draft_report()[0]["text"].replace("days, but", "days (99,999 EUR), but")}])
    return {"sentences": len(results), "all_ok": all(r["ok"] for r in results), "tampered_caught": not tampered[0]["ok"]}


def evaluate_swarm() -> dict:
    from scrt.workflow import investigate
    rows = []
    for c in cases():
        run = investigate(c["case_id"])
        rows.append({"case": c["case_id"], "title": c["title"][:45], "status": run["status"],
                     "path": [h["from"] for h in run.get("handoffs", [])]})
    closed = {r["case"] for r in rows if r["status"] == "closed"}
    return {"cases": len(rows), "closed": len(closed), "waiting": sum(r["status"] == "waiting_approval" for r in rows), "rows": rows}


def evaluate_optimizer() -> dict:
    f = frontier()
    return {"never_worse_than_greedy": bool((f["risk_removed"] >= f["greedy"]).all()),
            "best_gain_eur": int((f["risk_removed"] - f["greedy"]).max())}


if __name__ == "__main__":
    for name, fn in [("Risks", evaluate_risks), ("Traps", evaluate_traps), ("Data audit", evaluate_data_audit),
                     ("Report", evaluate_report), ("Optimizer", evaluate_optimizer)]:
        print(name, fn())
    swarm = evaluate_swarm()
    print("Swarm", {k: v for k, v in swarm.items() if k != "rows"})
    for r in swarm["rows"]:
        print("  ", r)
