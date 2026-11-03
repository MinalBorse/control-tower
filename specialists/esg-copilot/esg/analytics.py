"""
analytics.py
============
ESG / CSRD REPORTING for Werk Nord, 2026 year to date (code only; the AI writes text around the numbers).

ENVIRONMENT  Scope 1 (gas, fleet diesel), Scope 2 location-based AND market-based (green certificates),
             Scope 3 (from the Supply Chain Tower), energy per unit, water, waste
SOCIAL       headcount and gender split, accidents (lost-time incidents, near misses), training hours
GOVERNANCE   code-of-conduct training completion
DATA QUALITY implausible values (a unit error), missing months, expired certificates  -> FLAGGED, never fixed silently
DOUBLE MATERIALITY (CSRD): a topic is material if its IMPACT on people/planet OR its FINANCIAL effect on the
             company scores >= 3 (scale 1-5)
REPORT       every sentence cites its data row; an AUDITOR re-computes and checks every number (as in the
             Supply Chain Tower). CSRD rules have been changing: check the current requirements.
"""

import re

import pandas as pd

from esg import config

MONTHS = [f"2026-{m:02d}" for m in range(1, 11)]


def energy_data() -> pd.DataFrame:
    rows = []
    for i, m in enumerate(MONTHS):
        electricity = 410_000 + 8_000 * (i % 3)
        if m == "2026-07":
            electricity = 410                                     # PLANTED: reported in MWh, labelled kWh
        rows.append({"month": m, "electricity_kwh": electricity, "gas_kwh": 180_000 - 9_000 * min(i, 5) + (30_000 if i > 8 else 0),
                     "diesel_l": 6_000, "water_m3": None if m == "2026-08" else 2_100, "waste_t": 38.0, "units_produced": 52_000})
    return pd.DataFrame(rows)


CERTIFICATES = pd.DataFrame([("GO-2026-A", "2026-01-01", "2026-06-30", 2_500_000)], columns=["certificate", "valid_from", "valid_to", "kwh"])


def data_quality() -> pd.DataFrame:
    e = energy_data()
    issues = []
    for r in e.itertuples():
        if r.electricity_kwh < 10_000:
            issues.append((r.month, "electricity", f"{r.electricity_kwh} kWh is implausible for the plant: probably MWh", "flag"))
        if pd.isna(r.water_m3):
            issues.append((r.month, "water", "missing reading", "estimate needed and disclosed as estimate"))
    expired_after = CERTIFICATES["valid_to"].max()
    issues.append((f"after {expired_after}", "Scope 2 market-based", "green certificates expired on 2026-06-30: July-October are NOT covered", "flag"))
    return pd.DataFrame(issues, columns=["month", "metric", "issue", "treatment"])


def emissions() -> dict:
    e = energy_data().copy()
    e["electricity_kwh_fixed"] = e["electricity_kwh"].where(e["electricity_kwh"] >= 10_000, e["electricity_kwh"] * 1000)
    scope1 = (e["gas_kwh"].sum() * config.FACTOR_GAS_KG_KWH + e["diesel_l"].sum() * config.FACTOR_DIESEL_KG_L) / 1000
    scope2_location = e["electricity_kwh_fixed"].sum() * config.FACTOR_ELECTRICITY_KG_KWH / 1000
    covered = e[e["month"] <= "2026-06"]["electricity_kwh_fixed"].sum()
    scope2_market = (e["electricity_kwh_fixed"].sum() - covered) * config.FACTOR_ELECTRICITY_KG_KWH / 1000
    scope2_market_claimed = 0.0                                    # what was claimed: "100 % green" for the whole year
    return {"scope1_t": round(scope1), "scope2_location_t": round(scope2_location), "scope2_market_t": round(scope2_market),
            "scope2_market_claimed_t": scope2_market_claimed, "scope3_t": config.SCOPE3_T,
            "total_location_t": round(scope1 + scope2_location + config.SCOPE3_T),
            "kwh_per_unit": round(e["electricity_kwh_fixed"].sum() / e["units_produced"].sum(), 2)}


def social() -> dict:
    return {"headcount": 412, "women_pct": 27.4, "lost_time_incidents": 0, "near_misses_q4": 4, "training_h_per_employee": 14.2,
            "code_of_conduct_trained_pct": 88.0}


MATERIALITY = pd.DataFrame([("Climate change (E1)", 4, 4), ("Pollution (E2)", 2, 2), ("Water (E3)", 2, 1), ("Resource use and circularity (E5)", 3, 3),
                            ("Own workforce (S1)", 4, 3), ("Workers in the value chain (S2)", 4, 2), ("Consumers and end users (S4)", 2, 2),
                            ("Business conduct (G1)", 3, 3)], columns=["topic", "impact", "financial"])


def materiality() -> pd.DataFrame:
    m = MATERIALITY.copy()
    m["material"] = (m["impact"] >= config.MATERIALITY_THRESHOLD) | (m["financial"] >= config.MATERIALITY_THRESHOLD)
    return m


def draft_report() -> list[dict]:
    em, so = emissions(), social()
    return [{"text": f"Scope 1 emissions were {em['scope1_t']:,} tonnes of CO2.", "citation": "emissions:scope1_t"},
            {"text": f"Scope 2 location-based emissions were {em['scope2_location_t']:,} tonnes.", "citation": "emissions:scope2_location_t"},
            {"text": f"Scope 2 market-based emissions were {em['scope2_market_t']:,} tonnes, because the green certificates expired in June.",
             "citation": "emissions:scope2_market_t"},
            {"text": f"There were {so['lost_time_incidents']} lost-time incidents and {so['near_misses_q4']} near misses in the fourth quarter.",
             "citation": "social:near_misses_q4"},
            {"text": "Our electricity was 100 % green in 2026.", "citation": "emissions:scope2_market_claimed_t"}]   # PLANTED: false claim


def audit(sentences: list[dict]) -> list[dict]:
    em, so = emissions(), social()
    results = []
    for s in sentences:
        table, key = s["citation"].split(":")
        row = {"emissions": em, "social": so}.get(table, {})
        allowed = {round(float(v), 1) for v in row.values()}
        numbers = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*\.?\d*", s["text"])]
        missing = [n for n in numbers if round(n, 1) not in allowed and n not in (1, 2, 3, 2026)]
        problem = f"numbers not in the source: {missing}" if missing else ""
        if "100 % green" in s["text"] and em["scope2_market_t"] > 0:
            problem = "claim contradicted: certificates cover only January-June"
        results.append({**s, "ok": not problem, "problem": problem})
    return results


def evaluate() -> dict:
    dq = data_quality()
    results = audit(draft_report())
    return {"Unit error flagged (July)": ((dq["month"] == "2026-07") & (dq["metric"] == "electricity")).any(),
            "Missing water month flagged": ((dq["month"] == "2026-08") & (dq["metric"] == "water")).any(),
            "Expired certificates flagged": dq["metric"].str.contains("market-based").any(),
            "False '100 % green' claim caught by the auditor": not results[-1]["ok"],
            "Correct sentences pass": all(r["ok"] for r in results[:-1]),
            "Climate and own workforce are material": set(materiality().query("material")["topic"]) >= {"Climate change (E1)", "Own workforce (S1)"},
            "Unit correction changes Scope 2 a lot": emissions()["scope2_location_t"] > 1_000}
