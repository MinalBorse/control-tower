"""
esg.py
======
SUSTAINABILITY and DUE DILIGENCE (code only; the AI only writes text around these numbers).

1. SCOPE 3 EMISSIONS per supplier:  energy (kWh) x emission factor (kg CO2 per kWh) / 1000 = tonnes CO2
   + a PLAUSIBILITY AUDIT: an industrial supplier using < 1,000 kWh a year is not believable;
     it is almost always MWh labelled as kWh (planted trap: PolyChem). We FLAG it, we never fix it silently.
2. ENERGY SWITCH: Folien KG moved to coal power in September -> how much more CO2 (story S4).
3. LkSG DUE DILIGENCE (German Supply Chain Act): risk per supplier from country risk + verified
   allegations + missing audits -> required measures. Check the law's CURRENT status before real use.
4. DECARBONISATION: cost per tonne of CO2 avoided per measure (a marginal abatement cost curve).
"""

import pandas as pd

from scrt.data_generator import load
from scrt.verification import verified_events

PLAUSIBLE_MIN_KWH = 1_000
LKSG_COUNTRY_RISK = {"DE": 1, "NL": 1, "BE": 1, "SE": 1, "AT": 1, "IT": 2, "CZ": 2, "PL": 2, "CL": 3, "BR": 3,
                     "TW": 2, "CN": 4, "ID": 4, "AE": 3}      # 1 low ... 5 very high (synthetic index)


def scope3() -> pd.DataFrame:
    table = load("emissions").merge(load("suppliers")[["supplier_id", "name", "tier", "country"]], on="supplier_id")
    table["plausible"] = table["energy_reported"] >= PLAUSIBLE_MIN_KWH
    table["audit_note"] = ["" if ok else "Energy implausibly low: probably MWh labelled as kWh. Ask the supplier to confirm."
                           for ok in table["plausible"]]
    table["tco2_reported"] = (table["energy_reported"] * table["factor_kg_per_kwh"] / 1000).round(1)
    # The CORRECTED value is shown next to the reported one; a human decides which to report.
    table["tco2_if_mwh"] = [round(e * 1000 * f / 1000, 1) if not ok else t for e, f, ok, t in
                            zip(table["energy_reported"], table["factor_kg_per_kwh"], table["plausible"], table["tco2_reported"])]
    return table


def energy_switch_effect(supplier_id: str = "S03") -> dict:
    row = load("emissions").set_index("supplier_id").loc[supplier_id]
    before = row["energy_reported"] * 0.38 / 1000              # grid mix before the switch
    after = row["energy_reported"] * row["factor_kg_per_kwh"] / 1000
    return {"supplier_id": supplier_id, "changed": row["source_changed"], "tco2_before": round(float(before), 1),
            "tco2_after": round(float(after), 1), "increase_pct": round(float(after / before - 1) * 100, 1)}


def lksg_assessment() -> pd.DataFrame:
    suppliers = load("suppliers")
    allegations = verified_events()
    allegations = allegations[allegations["topic"] == "esg"]
    docs = load("esg_docs")
    rows = []
    for s in suppliers.itertuples():
        country = LKSG_COUNTRY_RISK.get(s.country, 3)
        alleged = s.supplier_id in set(allegations["supplier_id"])
        no_audit = docs[(docs["text"].str.contains(s.name)) & (docs["text"].str.contains("no audit"))].shape[0] > 0
        # Indirect suppliers enter the analysis when there are concrete indications ("substantiated knowledge").
        score = country * 15 + (50 if alleged else 0) + (15 if no_audit else 0)
        level = "high" if score >= 75 else "medium" if score >= 45 else "low"
        measures = []
        if alleged:
            measures += ["Request an independent audit of the site", "Agree a remediation plan with the direct supplier"]
        if level != "low" and not alleged:
            measures.append("Send the supplier code of conduct and a self-assessment questionnaire")
        rows.append({"supplier_id": s.supplier_id, "name": s.name, "tier": s.tier, "country": s.country,
                     "country_risk": country, "allegation_verified": alleged, "score": score, "level": level,
                     "measures": "; ".join(measures)})
    return pd.DataFrame(rows).sort_values("score", ascending=False)


MEASURES = [   # (measure, tonnes CO2 avoided per year, cost per year in EUR)  -- all assumptions
    ("Shift 30 % more film volume to Westpack (renewable)", 70, 6_000),
    ("Green-power clause in the Kabelwerk Ost contract", 110, 18_000),
    ("Ask Folien KG to buy renewable electricity certificates", 230, 9_000),
    ("Rail instead of truck for steel from Salzgitter", 45, 12_000),
    ("Recycled aluminium for housings (Precision Cast)", 160, 40_000),
]


def abatement_curve() -> pd.DataFrame:
    table = pd.DataFrame(MEASURES, columns=["measure", "tco2_avoided", "cost_eur"])
    table["eur_per_tco2"] = (table["cost_eur"] / table["tco2_avoided"]).round(0)
    return table.sort_values("eur_per_tco2")
