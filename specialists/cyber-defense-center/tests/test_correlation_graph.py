"""Correlation, the challenger's business checks, and the attack graph."""

from cyber.attack_graph import blast_radius
from cyber.correlation import TACTIC_ORDER, incident_alerts, incidents


def test_three_attacks_open_three_traps_closed():
    statuses = [i["status"] for i in incidents()]     # a list, not a dict keyed by title (titles can repeat)
    assert statuses.count("open") == 3 and statuses.count("false_positive") == 3


def test_false_positives_carry_the_business_reason():
    reasons = " ".join(i["explanation"] for i in incidents() if i["status"] != "open")
    assert "business trip" in reasons and "CHG-2231" in reasons and "nightly-offsite" in reasons


def test_attack_chain_is_in_attck_order():
    phishing = next(i for i in incidents() if "Impact" in i["tactics"])
    order = [TACTIC_ORDER.index(t) for t in phishing["tactics"]]
    assert order == sorted(order) and phishing["tactics"][0] == "Initial Access" and phishing["tactics"][-1] == "Impact"
    assert incident_alerts(phishing["incident_id"])["step"].tolist() == list(range(1, len(phishing["alerts"]) + 1))


def test_gateway_does_not_glue_incidents_together():
    supplier = next(i for i in incidents() if "ot" in i["areas"])
    assert "unknown user" not in supplier["entities"]          # the injection login also passed the VPN


def test_blast_radius():
    victim = blast_radius("j.wagner")
    assert victim["paths"]["PLC-L3A"] == ["j.wagner", "LT-117", "SRV-PLAN01", "PLC-L3A"]
    assert "PLC-M05" in blast_radius("ext_lager_service")["critical"]
