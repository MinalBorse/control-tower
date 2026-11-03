"""Risk scores, ESG, LkSG and the optimizer."""

from scrt import evaluation
from scrt.esg import energy_switch_effect, lksg_assessment, scope3
from scrt.optimizer import MANDATORY, greedy, optimise
from scrt.risk_scores import supplier_scores


def test_every_planted_risk_flagged():
    assert evaluation.evaluate_risks()["recall"] == 1.0


def test_sanctions_score_is_maximal():
    assert supplier_scores().set_index("supplier_id").loc["S22", "geopolitical"] == 100


def test_unit_error_flagged_not_fixed():
    row = scope3().set_index("supplier_id").loc["S14"]
    assert not row["plausible"] and row["tco2_reported"] == 0.1 and row["tco2_if_mwh"] == 100.0


def test_coal_switch():
    assert energy_switch_effect("S03")["increase_pct"] == 150.0


def test_lksg_high_risk_at_the_tin_smelter():
    top = lksg_assessment().iloc[0]
    assert top["name"] == "Bangka Tin Works" and top["level"] == "high" and "audit" in top["measures"]


def test_optimizer_respects_budget_and_mandatory_actions():
    result = optimise(150_000)
    assert result["total_cost"] <= 150_000 and MANDATORY <= set(result["chosen"]["mitigation_id"])


def test_optimizer_never_worse_than_greedy():
    assert evaluation.evaluate_optimizer()["never_worse_than_greedy"]
    assert optimise(200_000)["risk_removed"] > greedy(200_000)["risk_removed"]
