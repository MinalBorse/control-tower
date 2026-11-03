"""The hierarchical company review (CEO -> division leads -> departments)."""

from tower import evaluation, memory
from tower.health import division_scores
from tower.hierarchy import rank_priorities, resume_review, run_review


def test_every_department_reviewed_once_in_four_division_teams():
    result = evaluation.evaluate_hierarchy()
    assert result["divisions"] == 4 and result["departments_reviewed"] == 32 and result["each_department_once"]


def test_safety_first_and_only_red_departments():
    result = evaluation.evaluate_hierarchy()
    assert result["safety_first"] and result["all_priorities_red"]
    assert result["priorities"] == ["Health & Safety", "Strategy", "Treasury"]      # 4.4: three key results off track, the week-8 cash gap


def test_rank_without_a_safety_problem_is_lowest_score_first():
    reports = [{"departments": [{"department": "hr", "label": "HR", "score": 40, "light": "red", "detail": "", "warnings": []},
                                {"department": "it", "label": "IT", "score": 20, "light": "red", "detail": "", "warnings": []},
                                {"department": "rd", "label": "R&D", "score": 90, "light": "green", "detail": "", "warnings": []}]}]
    assert [p["label"] for p in rank_priorities(reports)] == ["IT", "HR"]


def test_division_reports_match_the_health_score():
    review = run_review(4)
    scores = division_scores(4)
    assert all(abs(r["score"] - scores[r["division"]]["score"]) < 0.11 for r in review["divisions"])


def test_approval_logs_the_priority_actions():
    before = len(memory.get_outbox())
    review = run_review(4)
    resume_review(review["thread_id"], "approve")
    assert len(memory.get_outbox()) == before + len(review["priorities"])
