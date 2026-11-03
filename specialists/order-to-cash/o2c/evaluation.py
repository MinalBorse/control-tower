"""evaluation.py: every check against the planted stories. Run: python -m o2c.evaluation"""

from o2c import analytics as a


def evaluate() -> dict:
    m = a.margins()
    lk = a.leakage()
    return {
        "O1 the rush order is the only loss": list(m[m["margin"] < 0]["order_id"]) == ["ORD-1077"],
        "O1 wrong tariff class found": "ORD-1077" in set(a.customs_check().query("status != 'correct'")["order_id"]),
        "O2 Ben has the most leakage orders": lk["rep"].value_counts().idxmax() == "Ben",
        "O3 SpeedTrans overcharges found (3)": len(a.freight_audit().query("status == 'overcharged'")) == 3,
        "O4 picking routes shorter": a.picking()["saving_pct"].mean() > 10,
        "O5 fewer trucks after optimising": a.loading()["trucks_optimised"].sum() < a.loading()["trucks_now"].sum(),
        "T1 key-customer discount not flagged": "ORD-1091" not in set(lk["order_id"]),
        "T2 CHF shows a gain": float(a.fx_exposure().set_index("currency").loc["CHF", "fx_effect_eur"]) > 0,
        "T3 vague but correct declaration not flagged": a.customs_check().query("description_note != ''")["status"].eq("correct").all(),
        "Hedging narrows the worst case": a.hedge_simulation()["hedged"].quantile(0.05) > a.hedge_simulation()["unhedged"].quantile(0.05),
    }


if __name__ == "__main__":
    results = evaluate()
    for name, ok in results.items():
        print(("PASS " if ok else "FAIL ") + name)
    print(f"{sum(results.values())} of {len(results)} pass")
