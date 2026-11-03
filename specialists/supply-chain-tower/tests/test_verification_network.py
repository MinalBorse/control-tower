"""News verification, hazards and the network (time to survive vs time to recover)."""

import pytest

from scrt import evaluation
from scrt.network import concentration, path_to_products, resilience
from scrt.verification import resolve, verified_news


@pytest.mark.parametrize("news_id, status", [("N01", "verified"), ("N03", "verified"), ("N04", "verified"), ("N06", "verified"),
                                             ("N07", "not our supplier"), ("N08", "unconfirmed"), ("N09", "stale")])
def test_news_status(news_id, status):
    assert verified_news().set_index("news_id").loc[news_id, "status"] == status


def test_all_traps_rejected():
    assert all(evaluation.evaluate_traps().values())


def test_name_alike_needs_name_and_country():
    assert resolve("Kontakt Systems AG", "CH")[0] == [] and resolve("Kontakt GmbH", "DE")[0] == ["S01"]


def test_typhoon_gap():
    r = resilience("S11", extra_delay_days=6)            # 6 days of port closure
    assert (r["tts_days"], r["ttr_days"], r["gap_days"]) == (14.0, 24, 10.0) and r["products"] == ["P-A", "P-B"]


def test_hidden_tier3_chain():
    assert path_to_products("S21") == ["Bangka Tin Works", "Formosa Microparts", "Kontakt GmbH", "electronic connector", "P-A"]


def test_single_source_components():
    assert (concentration().set_index("component").loc["C-12", "hhi"]) == 10000
