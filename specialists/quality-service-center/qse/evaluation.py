"""evaluation.py: every check against the planted stories. Run: python -m qse.evaluation"""

from qse import release2, reliability, service, spc
from qse.traceability import recall_scope, suspect_batches, supplier_recovery


def evaluate() -> dict:
    signal = spc.first_signal()
    gauges = spc.gauge_rr().set_index("gauge")
    claims = reliability.validate_claims().set_index("claim_id")
    worn = reliability.weibull_fit("worn-tool housings")
    batches = suspect_batches()
    vision = release2.inspect_batch()
    return {
        "Q1 drift found before bad parts": signal["days_of_warning"] is not None and signal["days_of_warning"] > 0,
        "Q1 Cpk below 1.33 in the worn period": bool((spc.capability()["cpk"] < 1.33).any()),
        "Q1 Weibull shows wear-out (beta > 1.5)": worn["beta"] is not None and worn["beta"] > 1.5,
        "Q1 suspect batches = the worn period": batches[-1] == "B-L2-050" and len(batches) >= 10,
        "Q1 recall smaller than without traceability": recall_scope(batches)["units"] < 1800,
        "Q2 supplier recovery found": supplier_recovery()["claims"] > 10,
        "Q3 lending technicians reduces SLA breaches": service.schedule(True)["sla_breaches"] < service.schedule(False)["sla_breaches"],
        "G1 bad gauge detected": gauges.loc["L1 shaft gauge", "grr_pct"] > 30 and gauges.loc["L2 bore gauge", "grr_pct"] < 10,
        "O1 single outlier, not a trend": list(spc.outliers()["day"]) == [12],
        "W1-W3 invalid claims rejected": all(claims.loc[c, "verdict"] != "valid" for c in ["WC-T001", "WC-T002", "WC-T003"]),
        "Vision accuracy >= 90 %": (vision["true"] == vision["predicted"]).mean() >= 0.9,
        "Voice of the customer purity >= 0.8": release2.voice_of_customer()["purity"] >= 0.8,
        "CAPA: only the tool fix is proven": list(release2.capa_effectiveness()["effective"]) == [True, False, False],
        "FMEA: field data raises the bore risk": bool(release2.fmea_updated().set_index("fmea_id").loc["FM-01", "rpn_field"] > 64),
    }


if __name__ == "__main__":
    results = evaluate()
    for name, ok in results.items():
        print(("PASS " if ok else "FAIL ") + name)
    print(f"{sum(results.values())} of {len(results)} checks pass")
