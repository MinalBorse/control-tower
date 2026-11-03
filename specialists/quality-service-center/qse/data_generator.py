"""
data_generator.py
=================
FAKE but realistic quality and service data for Werk Nord, so we know the true story (ground truth)
and can measure the center. Everything is generated with fixed random seeds: same data every run.

TABLES (CSV files in data/):
    measurements   bore diameter of P-E housings on line L2: 5 parts per subgroup, 4 subgroups a day, 60 days
    gauge_study    a gauge R&R study: 10 parts x 3 operators x 3 repeats, for TWO gauges (L2 bore, L1 shaft)
    batches        one production batch per day, with the tool state
    units          the installed base: serial numbers of P-E machines, which batch their housing came from,
                   which customer has them, the seal batch inside
    claims         warranty claims (with traps), failure day in service, cost
    technicians    8 service technicians with region, skills and hours
    jobs           25 open service jobs with location, skill and SLA deadline
    service_notes  free-text notes from technicians (for voice-of-the-customer clustering)
    spare_demand   monthly demand per spare part (intermittent: many months with zero)
    fmea           failure modes with severity, occurrence and detection ratings
    capa           corrective actions with defect counts before and after
    changes        engineering change requests
    copq           monthly cost of poor quality by category
    ground_truth   the answer key

PLANTED STORIES
    Q1  the cutting insert on L2 wears from day 35: the bore mean drifts UP, SPC run rules fire before any part
        is out of tolerance, Cpk falls from about 1.6 to below 1.0; housings from batches day 35-50 fail in the field
    Q2  seal batch NS-0917 from Nordic Seals leaks: a supplier defect -> supplier recovery
    Q3  the North service region is overloaded: SLA breaches
TRAPS
    G1  the L1 shaft-length gauge is bad (gauge R&R > 30 %): it LOOKS like a process problem but is the gauge
    O1  one single outlier on day 12 (a dropped part): a special cause, not a trend
    W1  a claim for a unit outside its warranty;  W2 a misuse claim ("dropped during transport");  W3 a duplicate claim
"""

import numpy as np
import pandas as pd

from qse import config

DAYS = 60
START = pd.Timestamp("2026-07-01")
CUSTOMERS = {   # customer: (country, lat, lon, service region)
    "Hartmann": ("DE", 53.55, 9.99, "North"), "Becker": ("DE", 52.52, 13.40, "North"), "Krüger": ("DE", 53.08, 8.80, "North"),
    "Schulz": ("DE", 48.14, 11.58, "South"), "Lenz": ("DE", 48.78, 9.18, "South"), "Vogel": ("AT", 48.21, 16.37, "South"),
    "Weber": ("DE", 50.94, 6.96, "West"), "Fischer": ("DE", 51.23, 6.78, "West"), "Dupont": ("FR", 48.86, 2.35, "West"),
    "Novak": ("CZ", 50.08, 14.44, "South"),
}
WEAR_START_DAY, WEAR_END_DAY = 35, 50           # Q1: the worn insert is replaced on day 51


MEASUREMENT_SEED = 11   # its own seed, chosen so no CHANCE 3-sigma alarm hides the planted outlier (see README)


def generate(seed: int = 4) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    measure_rng = np.random.default_rng(MEASUREMENT_SEED)

    # ---------------- measurements (SPC) ----------------
    rows = []
    for day in range(DAYS):
        for sub in range(4):
            drift = 0.0020 * max(0, day - WEAR_START_DAY + 1) * (day <= WEAR_END_DAY)   # tool wear pushes the bore UP
            for part in range(5):
                value = config.NOMINAL_MM + drift + measure_rng.normal(0, 0.0085)
                if day == 12 and sub == 2 and part == 0:
                    value += 0.080                                  # O1: one dropped, deformed part, measured once
                rows.append({"day": day, "date": (START + pd.Timedelta(days=day)).strftime("%Y-%m-%d"),
                             "subgroup": day * 4 + sub, "part": part, "bore_mm": round(value, 4)})
    measurements = pd.DataFrame(rows)

    # ---------------- gauge R&R study ----------------
    rows = []
    for gauge, part_sd, repeat_sd, operator_sd in [("L2 bore gauge", 0.0090, 0.0007, 0.0004), ("L1 shaft gauge", 0.0060, 0.0050, 0.0030)]:
        parts = rng.normal(0, part_sd, 10)
        operators = rng.normal(0, operator_sd, 3)
        for p in range(10):
            for o in range(3):
                for r in range(3):
                    rows.append({"gauge": gauge, "part": p, "operator": "ABC"[o], "trial": r,
                                 "value": round(parts[p] + operators[o] + rng.normal(0, repeat_sd), 5)})
    gauge_study = pd.DataFrame(rows)

    # ---------------- batches, units (installed base) ----------------
    batches = pd.DataFrame([{"batch": f"B-L2-{d:03d}", "day": d, "date": (START + pd.Timedelta(days=d)).strftime("%Y-%m-%d"),
                             "tool_state": "worn" if WEAR_START_DAY <= d <= WEAR_END_DAY else "ok"} for d in range(DAYS)])
    units, n = [], 0
    customers = list(CUSTOMERS)
    for d in range(DAYS):
        for _ in range(30):                                       # 30 machines built per day
            n += 1
            customer = customers[int(rng.integers(0, len(customers)))]
            seal = "NS-0917" if 20 <= d <= 27 else f"NS-{9 + d // 10:02d}{d % 30:02d}"
            units.append({"serial": f"PE-{n:05d}", "housing_batch": f"B-L2-{d:03d}", "seal_batch": seal, "customer": customer,
                          "country": CUSTOMERS[customer][0], "region": CUSTOMERS[customer][3],
                          "shipped": (START + pd.Timedelta(days=d + 3)).strftime("%Y-%m-%d")})
    units = pd.DataFrame(units)

    # ---------------- warranty claims ----------------
    # Failure time in service (days) follows a Weibull distribution. Worn-tool housings wear out much earlier.
    claims = []
    today = pd.Timestamp(config.TODAY)
    for u in units.itertuples():
        day = int(u.housing_batch[-3:])
        shipped = pd.Timestamp(u.shipped)
        age = (today - shipped).days
        if WEAR_START_DAY <= day <= WEAR_END_DAY:
            t = rng.weibull(2.2) * 260                             # Q1: shape 2.2 (wear-out), scale 260 days
            mode = "bore leak / noise"
        elif u.seal_batch == "NS-0917":
            t = rng.weibull(1.6) * 400                             # Q2: bad seals
            mode = "seal leak"
        else:
            t = rng.weibull(1.2) * 9000                            # normal: rare random failures
            mode = "other"
        if t <= age:
            claims.append({"claim_id": f"WC-{len(claims) + 1:04d}", "serial": u.serial, "date": (shipped + pd.Timedelta(days=int(t))).strftime("%Y-%m-%d"),
                           "days_in_service": int(t), "failure_mode": mode, "text": f"Customer reports {mode}.", "cost_eur": config.CLAIM_COST_EUR})
    # W1: a unit sold long before this data starts (outside the 365-day warranty)
    claims.append({"claim_id": "WC-T001", "serial": "PE-OLD-0042", "date": "2026-10-20", "days_in_service": 410,
                   "failure_mode": "other", "text": "Machine from 2025 stopped.", "cost_eur": config.CLAIM_COST_EUR})
    claims.append({"claim_id": "WC-T002", "serial": units.iloc[100].serial, "date": "2026-10-22", "days_in_service": 40,
                   "failure_mode": "other", "text": "Housing cracked, the machine was dropped during transport.", "cost_eur": config.CLAIM_COST_EUR})
    first_real = claims[0]
    claims.append({**first_real, "claim_id": "WC-T003"})                                          # W3: duplicate of the first claim
    claims = pd.DataFrame(claims)

    # ---------------- technicians and jobs ----------------
    technicians = pd.DataFrame([("T1", "Anna Weiss", "North", "mechanical|electrical", 40), ("T2", "Jonas Berg", "North", "mechanical", 40),
                                ("T3", "Lea Hahn", "South", "mechanical|electrical", 40), ("T4", "Marc Roth", "South", "electrical", 32),
                                ("T5", "Eva Lang", "West", "mechanical", 40), ("T6", "Paul Klein", "West", "mechanical|electrical", 40),
                                ("T7", "Ida Vogt", "South", "mechanical", 24), ("T8", "Tim Brandt", "West", "electrical", 32)],
                               columns=["tech_id", "name", "region", "skills", "hours"])
    jobs = []
    regions = ["North"] * 13 + ["South"] * 6 + ["West"] * 6               # Q3: North gets far more jobs
    for i, region in enumerate(regions):
        customer = rng.choice([c for c, v in CUSTOMERS.items() if v[3] == region])
        jobs.append({"job_id": f"J{i + 1:02d}", "customer": customer, "region": region, "skill": "mechanical" if i % 3 else "electrical",
                     "hours": int(rng.integers(4, 9)), "sla_hours": int(rng.choice([24, 48, 72])),
                     "lat": CUSTOMERS[customer][1], "lon": CUSTOMERS[customer][2]})
    jobs = pd.DataFrame(jobs)

    # ---------------- service notes (voice of the customer) ----------------
    topics = {"bore": ["knocking noise from the housing", "housing bore worn, replaced the housing", "bore damaged, housing noise",
                       "loud housing noise after months"],
              "seal": ["seal leaking, replaced the seal kit", "gasket leak at the seal", "seal failed, leak under the gasket"],
              "misuse": ["dropped during transport", "wrong lubricant used by the operator", "operator overloaded the spindle"],
              "display": ["display error code E42", "software display frozen, restarted", "screen error after the software update"]}
    notes = []
    for topic, weight in [("bore", 30), ("seal", 18), ("misuse", 10), ("display", 12)]:
        for i in range(weight):
            notes.append({"note_id": f"SN-{len(notes) + 1:03d}", "true_topic": topic,
                          "text": rng.choice(topics[topic]) + rng.choice([".", ", customer unhappy.", ", fixed on site.", ", needs follow up."])})
    service_notes = pd.DataFrame(notes).sample(frac=1, random_state=1).reset_index(drop=True)

    # ---------------- spare parts demand (intermittent) ----------------
    months = pd.date_range("2025-11-01", "2026-10-01", freq="MS").strftime("%Y-%m")
    spare = []
    for part, p, size in [("HOUSING-PE", 0.35, 6), ("SEAL-KIT", 0.6, 10), ("DISPLAY-UNIT", 0.25, 2), ("BEARING-SET", 0.3, 3)]:
        for i, m in enumerate(months):
            boost = 3 if part == "HOUSING-PE" and i >= 9 else 1                 # Q1 shows up as housing demand
            demand = int(rng.poisson(size * boost)) if rng.random() < p * boost else 0
            spare.append({"part": part, "month": m, "demand": demand})
    spare_demand = pd.DataFrame(spare)

    # ---------------- FMEA, CAPA, engineering changes ----------------
    fmea = pd.DataFrame([("FM-01", "Bore oversize -> oil leak", "P-E housing", 8, 2, 4), ("FM-02", "Seal hardens -> leak", "P-E seal", 7, 3, 5),
                         ("FM-03", "Display software freeze", "P-E control", 5, 3, 3), ("FM-04", "Housing crack", "P-E housing", 9, 1, 3)],
                        columns=["fmea_id", "failure_mode", "item", "severity", "occurrence", "detection"])
    capa = pd.DataFrame([("CA-01", "Fixed tool-change interval for L2 inserts", "bore", 500, 46, 500, 3),
                         ("CA-02", "Incoming inspection of every seal batch", "seal", 400, 18, 400, 15),
                         ("CA-03", "Display firmware 2.1", "display", 300, 9, 300, 8)],
                        columns=["capa_id", "action", "topic", "parts_before", "defects_before", "parts_after", "defects_after"])
    changes = pd.DataFrame([("ECR-301", "Harder coating for the P-E housing bore", "P-E housing", "Reduce bore wear", "open"),
                            ("ECR-302", "Tool-change interval 600 parts for L2 inserts", "L2 process", "Prevent drift", "open")],
                           columns=["ecr_id", "title", "item", "reason", "status"])
    copq = pd.DataFrame([{"month": m, "prevention": 4000, "appraisal": 9000 + 300 * i, "internal_failure": 6000 + (5000 if i >= 1 else 0),
                          "external_failure": 3000 + 9000 * max(0, i - 1)} for i, m in enumerate(["2026-07", "2026-08", "2026-09", "2026-10"])])
    ground_truth = pd.DataFrame([("Q1", "drift", "L2 bore"), ("Q1", "bad_batches", f"B-L2-{WEAR_START_DAY:03d}..B-L2-{WEAR_END_DAY:03d}"),
                                 ("Q2", "supplier", "NS-0917"), ("Q3", "overload", "North"), ("G1", "gauge", "L1 shaft gauge"),
                                 ("O1", "outlier", "day 12"), ("W1", "invalid_claim", "WC-T001"), ("W2", "invalid_claim", "WC-T002"),
                                 ("W3", "invalid_claim", "WC-T003")], columns=["story", "kind", "subject"])
    return {"measurements": measurements, "gauge_study": gauge_study, "batches": batches, "units": units, "claims": claims,
            "technicians": technicians, "jobs": jobs, "service_notes": service_notes, "spare_demand": spare_demand, "fmea": fmea,
            "capa": capa, "changes": changes, "copq": copq, "ground_truth": ground_truth}


TABLES = ["measurements", "gauge_study", "batches", "units", "claims", "technicians", "jobs", "service_notes", "spare_demand",
          "fmea", "capa", "changes", "copq", "ground_truth"]


def ensure_data_exists() -> None:
    """Create every CSV if ANY is missing (a lesson from the Supply Chain Tower)."""
    if all((config.DATA_DIR / f"{t}.csv").exists() for t in TABLES):
        return
    for name, table in generate().items():
        table.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    ensure_data_exists()
    return pd.read_csv(config.DATA_DIR / f"{name}.csv", keep_default_na=False)
