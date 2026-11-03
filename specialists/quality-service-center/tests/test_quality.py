"""SPC, gauge R&R, warranty, traceability: the Release 1 analytics."""

from qse import config, reliability, spc
from qse.evaluation import evaluate
from qse.traceability import change_impact, recall_scope, supplier_recovery, suspect_batches


def test_every_planted_story_passes():
    failed = [name for name, ok in evaluate().items() if not ok]
    assert failed == []


def test_run_rules_warn_before_bad_parts():
    s = spc.first_signal()
    assert s["first_trend_day"] == 36 and s["first_out_of_tolerance_day"] == 50 and s["days_of_warning"] == 14


def test_single_outlier_is_not_a_trend():
    assert list(spc.outliers()["day"]) == [12]


def test_capability_falls_and_recovers():
    cpk = spc.capability().set_index("days")["cpk"]
    assert cpk["0-9"] > config.CPK_MIN > cpk["40-49"]


def test_bad_gauge_trap():
    g = spc.gauge_rr().set_index("gauge")
    assert g.loc["L1 shaft gauge", "verdict"] == "measurement system NOT acceptable"
    assert g.loc["L2 bore gauge", "verdict"] == "acceptable"


def test_claim_validation():
    v = reliability.validate_claims().set_index("claim_id")["verdict"]
    assert v["WC-T001"].startswith("invalid") and v["WC-T002"] == "invalid: misuse" and v["WC-T003"] == "invalid: duplicate"


def test_weibull_wear_out_and_small_sample_guard():
    assert reliability.weibull_fit("worn-tool housings")["beta"] > 1.5
    assert reliability.weibull_fit("other units")["beta"] is None          # too few failures: no fake forecast


def test_recall_scope_is_exact():
    scope = recall_scope(suspect_batches())
    assert scope["batches"][0] == "B-L2-036" and scope["batches"][-1] == "B-L2-050"
    assert scope["units"] == 450 and scope["cost_eur"] == 450 * config.RECALL_VISIT_EUR


def test_supplier_recovery_and_change_impact():
    assert supplier_recovery()["claims"] > 10
    assert change_impact("ECR-302")["approver"] == "engineering lead"
