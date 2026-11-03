"""Service optimisation, spare parts and every Release 2 feature."""

from qse import release2, service


def test_optimiser_lends_technicians():
    alone, shared = service.schedule(False), service.schedule(True)
    assert shared["sla_breaches"] < alone["sla_breaches"]
    hours = shared["plan"].groupby("tech_id")["hours_incl_travel"].sum()
    caps = service.load("technicians").set_index("tech_id")["hours"]
    assert all(hours[t] <= caps[t] + 1e-6 for t in hours.index)                 # capacity respected


def test_skills_respected():
    plan = service.schedule()["plan"]
    techs = service.load("technicians").set_index("tech_id")["skills"]
    assert all(row.skill in techs[row.tech_id] for row in plan.itertuples())


def test_tsb_follows_a_part_going_obsolete():
    fading = [3, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    assert service.tsb(fading) < service.croston(fading)          # regression: Croston ignored the trailing zeros
    assert service.tsb([0, 0, 0]) == 0.0


def test_vision_sends_uncertain_parts_to_a_person():
    clean, noisy = release2.inspect_batch(), release2.inspect_batch(noise_boost=0.15)
    assert (clean["true"] == clean["predicted"]).mean() >= 0.9
    assert noisy["to_person"].sum() > clean["to_person"].sum()                 # harder images -> more human checks


def test_voice_of_customer_finds_the_topics():
    assert release2.voice_of_customer()["purity"] >= 0.8


def test_fmea_uses_field_data():
    f = release2.fmea_updated().set_index("fmea_id")
    assert f.loc["FM-01", "occurrence_field"] > f.loc["FM-01", "occurrence"]


def test_capa_test():
    assert list(release2.capa_effectiveness()["effective"]) == [True, False, False]


def test_audit_readiness_lists_iso_clauses():
    assert release2.audit_readiness()["clause"].str.startswith("ISO 9001").all()
