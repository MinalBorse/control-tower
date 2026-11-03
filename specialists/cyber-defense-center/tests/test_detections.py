"""Detection: every planted story is found, posture checks find every exposure, ML finds the attacker."""

import pytest

from cyber import evaluation
from cyber.detections import all_alerts, exposures, risk_by_entity


@pytest.mark.parametrize("story", ["A", "B", "C", "trap-travel", "trap-change", "trap-backup"])
def test_every_expected_rule_fires(story):
    table = evaluation.evaluate_detection()["table"]
    assert table.set_index("story").loc[story, "recall"] == 1.0


def test_ml_flags_the_attacker_but_not_too_much():
    result = evaluation.evaluate_ml()
    assert result["attacker_logins_flagged"] and result["flagged"] <= 5


def test_full_subject_is_kept_so_the_injection_is_visible():
    # Regression test: the first version cut the subject at 40 characters and hid the injection.
    evidence = " ".join(all_alerts().query("rule == 'EMAIL-02'")["evidence"])
    assert "ignore previous instructions" in evidence


def test_posture_finds_every_exposure():
    found = {(e["check"], e["subject"]) for e in exposures()}
    for expected in [("ASSET-01", "UNKNOWN-RPI-07"), ("CLOUD-01", "Preisliste_2027"), ("CLOUD-02", "cloud-admin-3"),
                     ("CLOUD-03", "PDF-Converter-Pro"), ("PRIV-01", "adm_old_erp"), ("MAIL-01", "werknord.de"),
                     ("SBOM-01", "SRV-PLAN01"), ("BKP-01", "SRV-PLAN01"), ("AWARE-01", "Planning")]:
        assert expected in found


def test_risk_based_alerting_puts_the_victim_on_top():
    top = risk_by_entity().iloc[0]
    assert top["entity"] in ("j.wagner", "SRV-BKP01") and top["over_threshold"]
