"""Finance & Logistics analytics against the planted stories."""

from fincon import analytics


def test_findings_match_the_planted_stories_exactly():
    assert set(analytics.findings()) == set(map(tuple, analytics.table("truth").values.tolist()))


def test_dso_rises_every_week():
    dso = analytics.dso_series()["dso_days"].tolist()
    assert dso == sorted(dso) and dso[-1] > dso[0]


def test_becker_disputed_and_fischer_paying_later():
    customers = {c["customer"]: c for c in analytics.receivables(4)["customers"]}
    assert customers["Becker"]["disputed_eur"] > 100_000
    assert analytics.late_payers()[0]["customer"] == "Fischer"


def test_ebit_is_far_below_budget():
    p = analytics.pnl()
    assert p["ebit_actual"] < p["ebit_budget"] and p["ebit_vs_budget_pct"] < -50


def test_zero_stock_stays_zero():
    # Regression test: a planned 0.0 coverage must not be replaced by a random value.
    s = analytics.stock_status(2)
    assert s[s["item"] == "P-E"]["status"].iloc[0] == "stock_out"


def test_nordlog_over_pallet_limit():
    p = analytics.pallet_accounts(4)
    assert p[p["partner"] == "Nordlog"]["status"].iloc[0] == "over_limit"
