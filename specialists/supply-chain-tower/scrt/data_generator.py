"""
data_generator.py
=================
Creates FAKE but realistic data about Werk Nord's whole supply network, as of 3 November 2026.

WHY fake data? Real supplier data is confidential, and with fake data we KNOW the true story
behind every risk (the ground truth), so we can measure how good the tower is.
The live connectors (live_data.py) can add REAL news and weather when online.

TABLES (one CSV each in data/):
    suppliers     30 suppliers in 3 tiers (tier 1 sells to us, tier 2 sells to tier 1, ...)
    components    what we buy, our stock, which products use it (bill of materials)
    products      Werk Nord's 8 products and their weekly revenue
    news          articles from different outlets (some true, some traps)
    hazards       weather and natural-hazard alerts with location and radius
    ports         port congestion
    sanctions     a sanctions list (synthetic names)
    credit        monthly credit ratings and payment delays per supplier
    emissions     energy use and emission factors per supplier (for Scope 3)
    esg_docs      supplier questionnaire answers and NGO reports (text, for RAG)
    commodities   monthly price index of steel, copper, tin, resin, energy
    mitigations   possible actions with their cost and risk reduction (for the optimizer)
    ground_truth  the answer key

PLANTED STORIES
    S1 Typhoon at Kaohsiung -> chip supplier Formosa Microparts (tier 2) -> C-12 connector -> products P-A, P-B
    S2 Lager AG (bearings) in financial distress: rating falls every month, late payments, news confirms
    S3 Forced-labour allegation at tin smelter Bangka Tin Works (tier 3, used in C-12 solder): LkSG case
    S4 Folien KG switched to coal power: Scope 3 emissions jump.  TRAP inside: PolyChem reports energy in
       MWh but labels it kWh, so its emissions look 1000x too small (the auditor must catch it)
    S5 Sanctions: the owner of Ural Metallurg Trading (tier 3, nickel for Stahl Nord) is on the list
TRAPS (must NOT become risks)
    T1 "Kontakt Systems AG" strike: a DIFFERENT company with a similar name (entity resolution)
    T2 "Fire at Stahl Nord": one blog only, nobody confirms it (verification)
    T3 Flood in Brazil, 600 km from our ore supplier (too far: not exposed)
    T4 An old 2024 article about a Lager AG recall, re-shared (stale news)
"""

import pandas as pd

from scrt import config

# ---------------------------------------------------------------------------
# The supply network: (id, name, tier, sells to, country, city, lat, lon, supplies, share %, spend EUR/yr,
#                      recovery days if disrupted, energy source, single source?)
# ---------------------------------------------------------------------------
SUPPLIERS = [
    # ---- tier 1: they sell directly to Werk Nord ----
    ("S01", "Kontakt GmbH", 1, "WERK-NORD", "DE", "Kassel", 51.31, 9.49, "C-12", 100, 1_800_000, 14, "grid mix", True),
    ("S02", "Lager AG", 1, "WERK-NORD", "DE", "Schweinfurt", 50.05, 10.23, "SB-12-SET", 100, 650_000, 60, "grid mix", True),
    ("S03", "Folien KG", 1, "WERK-NORD", "DE", "Bielefeld", 52.02, 8.53, "F-3", 70, 420_000, 10, "coal", False),
    ("S04", "Stahl Nord", 1, "WERK-NORD", "DE", "Salzgitter", 52.15, 10.33, "S-1", 60, 2_400_000, 21, "grid mix", False),
    ("S05", "Elbe Steel", 1, "WERK-NORD", "DE", "Magdeburg", 52.13, 11.63, "S-1", 40, 1_600_000, 21, "renewable", False),
    ("S06", "Westpack GmbH", 1, "WERK-NORD", "DE", "Dortmund", 51.51, 7.47, "F-3", 30, 180_000, 7, "renewable", False),
    ("S07", "Moto Drives", 1, "WERK-NORD", "IT", "Bologna", 44.49, 11.34, "M-7", 100, 900_000, 30, "grid mix", True),
    ("S08", "Precision Cast", 1, "WERK-NORD", "CZ", "Brno", 49.20, 16.61, "H-2", 100, 750_000, 25, "grid mix", True),
    ("S09", "Kabelwerk Ost", 1, "WERK-NORD", "PL", "Wroclaw", 51.11, 17.03, "W-4", 80, 520_000, 12, "coal", False),
    ("S10", "Nordic Seals", 1, "WERK-NORD", "SE", "Gothenburg", 57.71, 11.97, "G-5", 100, 210_000, 18, "renewable", True),
    # ---- tier 2: they sell to our tier-1 suppliers ----
    ("S11", "Formosa Microparts", 2, "S01", "TW", "Kaohsiung", 22.63, 120.30, "chips for C-12", 100, 0, 18, "grid mix", True),
    ("S12", "Shenzhen Pin Co", 2, "S01", "CN", "Shenzhen", 22.54, 114.06, "pins for C-12", 100, 0, 15, "coal", True),
    ("S13", "Ruhr Bearing Steel", 2, "S02", "DE", "Essen", 51.46, 7.01, "bearing steel", 100, 0, 30, "grid mix", True),
    ("S14", "PolyChem Rotterdam", 2, "S03", "NL", "Rotterdam", 51.92, 4.48, "resin for F-3", 100, 0, 9, "gas", True),
    ("S15", "Minas Ore", 2, "S04", "BR", "Belo Horizonte", -19.92, -43.94, "iron ore", 50, 0, 40, "grid mix", False),
    ("S16", "Baltic Ore", 2, "S04", "SE", "Kiruna", 67.86, 20.23, "iron ore", 50, 0, 40, "renewable", False),
    ("S17", "Alpen Nickel", 2, "S04", "AT", "Linz", 48.31, 14.29, "nickel", 70, 0, 25, "renewable", False),
    ("S18", "Emilia Magnets", 2, "S07", "IT", "Modena", 44.65, 10.93, "magnets for M-7", 100, 0, 35, "grid mix", True),
    ("S19", "Bohemia Alloys", 2, "S08", "CZ", "Ostrava", 49.82, 18.26, "aluminium alloy", 100, 0, 20, "coal", True),
    ("S20", "Silesia Copper", 2, "S09", "PL", "Legnica", 51.21, 16.16, "copper wire", 100, 0, 22, "coal", True),
    # ---- tier 3: they sell to our tier-2 suppliers ----
    ("S21", "Bangka Tin Works", 3, "S11", "ID", "Pangkal Pinang", -2.13, 106.11, "tin for solder", 100, 0, 30, "coal", True),
    ("S22", "Ural Metallurg Trading", 3, "S04", "AE", "Dubai", 25.20, 55.27, "nickel (trader)", 30, 0, 20, "unknown", False),
    ("S23", "Hsinchu Wafer", 3, "S11", "TW", "Hsinchu", 24.80, 120.97, "wafers", 100, 0, 45, "grid mix", True),
    ("S24", "Guangdong Copper", 3, "S12", "CN", "Foshan", 23.02, 113.12, "copper for pins", 100, 0, 18, "coal", True),
    ("S25", "Rheinland Coke", 3, "S13", "DE", "Duisburg", 51.43, 6.76, "coke", 100, 0, 15, "coal", True),
    ("S26", "Antwerp Polymers", 3, "S14", "BE", "Antwerp", 51.22, 4.40, "monomers", 100, 0, 12, "gas", True),
    ("S27", "Chile Copper Mining", 3, "S20", "CL", "Antofagasta", -23.65, -70.40, "copper ore", 100, 0, 50, "grid mix", True),
    ("S28", "Lombardy Rare Earths", 3, "S18", "IT", "Milan", 45.46, 9.19, "rare-earth oxide", 100, 0, 60, "grid mix", True),
    ("S29", "Pilsen Bauxite", 3, "S19", "CZ", "Pilsen", 49.74, 13.38, "bauxite", 100, 0, 30, "coal", True),
    ("S30", "Malmo Rubber", 3, "S10", "SE", "Malmo", 55.60, 13.00, "rubber compound", 100, 0, 14, "renewable", True),
]

# What Werk Nord buys: component -> (name, days of stock on hand, which products use it)
COMPONENTS = {
    "C-12": ("electronic connector", 9, ["P-A", "P-B"]),
    "SB-12-SET": ("spindle bearing set", 20, ["P-E"]),       # the M-05 spare from the maintenance story
    "F-3": ("packaging film", 12, ["P-C", "P-F", "P-G"]),
    "S-1": ("steel sheet", 15, ["P-D", "P-E", "P-H"]),
    "M-7": ("drive motor", 25, ["P-D", "P-H"]),
    "H-2": ("aluminium housing", 18, ["P-E", "P-G"]),
    "W-4": ("wiring harness", 14, ["P-A", "P-C"]),
    "G-5": ("rubber seal", 30, ["P-F"]),
}
PRODUCTS = {"P-A": 30_000, "P-B": 25_000, "P-C": 20_000, "P-D": 28_000, "P-E": 35_000, "P-F": 18_000,
            "P-G": 40_000, "P-H": 6_000}   # weekly revenue in EUR (rounded from the Sales copilot)

MONTHS = pd.date_range("2026-01-01", "2026-10-01", freq="MS")   # monthly history Jan-Oct


def generate() -> dict[str, pd.DataFrame]:
    columns = ["supplier_id", "name", "tier", "sells_to", "country", "city", "lat", "lon", "supplies", "share_pct",
               "annual_spend_eur", "recovery_days", "energy_source", "single_source"]
    suppliers = pd.DataFrame(SUPPLIERS, columns=columns)

    components = pd.DataFrame([{"component": c, "description": d, "stock_days": s, "used_in": "|".join(p)}
                               for c, (d, s, p) in COMPONENTS.items()])
    products = pd.DataFrame([{"product": p, "weekly_revenue_eur": r} for p, r in PRODUCTS.items()])

    # -----------------------------------------------------------------------
    # NEWS: (id, date, outlet, kind, title, mentioned name, country, topic)
    # kind = "news" (an outlet) or a STRUCTURED source (weather, port, credit, sanctions, ngo)
    # -----------------------------------------------------------------------
    news = pd.DataFrame([
        # S1 typhoon: two independent confirmations (an outlet AND port data AND a weather alert)
        ("N01", "2026-10-31", "Asia Shipping Daily", "news", "Typhoon closes Kaohsiung port for several days",
         "Kaohsiung", "TW", "weather"),
        ("N02", "2026-11-01", "Taipei Business Times", "news", "Formosa Microparts halts production after typhoon flooding",
         "Formosa Microparts", "TW", "weather"),
        # S2 Lager AG: financial news confirmed by the credit agency downgrade
        ("N03", "2026-10-28", "Handelsblatt-style Wire", "news", "Bearing maker Lager AG in talks with banks over liquidity",
         "Lager AG", "DE", "financial"),
        # S3 forced labour: an NGO report and a news outlet (two independent sources)
        ("N04", "2026-10-22", "Fair Supply Watch (NGO)", "ngo", "Report alleges forced labour at Bangka tin smelters",
         "Bangka Tin Works", "ID", "esg"),
        ("N05", "2026-10-24", "Global Metals Review", "news", "Tin buyers review contracts after forced-labour report on Bangka Tin Works",
         "Bangka Tin Works", "ID", "esg"),
        # S5 sanctions: the list itself is the structured source, plus one outlet
        ("N06", "2026-10-21", "Trade Compliance News", "news", "New sanctions target Ural Metallurg owner",
         "Ural Metallurg Trading", "AE", "sanctions"),
        # T1 name-alike company, different country
        ("N07", "2026-11-02", "Swiss Industry Post", "news", "Strike at Kontakt Systems AG in Zurich",
         "Kontakt Systems AG", "CH", "strike"),
        # T2 single blog, never confirmed
        ("N08", "2026-11-02", "metal-rumours.blog", "news", "Fire reported at Stahl Nord plant?", "Stahl Nord", "DE", "fire"),
        # T4 old article re-shared
        ("N09", "2024-03-12", "Industry Archive", "news", "Lager AG recalls bearing batch", "Lager AG", "DE", "quality"),
        # background: harmless news
        ("N10", "2026-10-30", "Logistics Weekly", "news", "Elbe Steel opens new solar roof", "Elbe Steel", "DE", "esg"),
    ], columns=["news_id", "date", "outlet", "kind", "title", "mentioned_name", "country", "topic"])

    hazards = pd.DataFrame([
        ("H01", "2026-10-31", "typhoon", "Kaohsiung", 22.63, 120.30, 150, "severe"),
        ("H02", "2026-11-01", "flood", "Mato Grosso", -15.60, -56.10, 150, "moderate"),     # T3: 600+ km from Minas Ore
        ("H03", "2026-10-29", "heatwave", "Seville", 37.39, -5.98, 200, "moderate"),          # no supplier near
    ], columns=["hazard_id", "date", "type", "area", "lat", "lon", "radius_km", "severity"])

    ports = pd.DataFrame([("Kaohsiung", "2026-11-01", 6, "closed for typhoon"), ("Rotterdam", "2026-11-01", 1, "normal"),
                          ("Hamburg", "2026-11-01", 2, "normal"), ("Shenzhen", "2026-11-01", 2, "normal")],
                         columns=["port", "date", "delay_days", "status"])

    sanctions = pd.DataFrame([("Ural Metallurg Trading", "AE", "2026-10-20", "owner listed (synthetic list)"),
                              ("Northwind Logistics FZE", "AE", "2026-09-02", "synthetic entry, not our supplier")],
                             columns=["name", "country", "listed_on", "reason"])

    # Monthly credit rating (AAA best ... CCC worst) and days late paying their own suppliers.
    rating_scale = ["AAA", "AA", "A", "BBB", "BB", "B", "CCC"]
    credit = []
    for sid, *_ in SUPPLIERS[:10]:                                       # we monitor tier-1 suppliers
        for i, month in enumerate(MONTHS):
            if sid == "S02":                                             # S2: Lager AG slides month after month
                rating = rating_scale[min(2 + i // 2, 6)]
                days_late = 2 + i * 4
            else:
                rating, days_late = "A", 2
            credit.append({"supplier_id": sid, "month": month.strftime("%Y-%m"), "rating": rating, "days_late": days_late})
    credit = pd.DataFrame(credit)

    # Emissions: energy used per year for our business and the emission factor (kg CO2 per kWh).
    factors = {"coal": 0.95, "gas": 0.40, "grid mix": 0.38, "renewable": 0.03, "unknown": 0.50}
    emissions = []
    for sid, name, tier, *_rest in SUPPLIERS:
        source = _rest[-2]
        energy_kwh = 400_000 if tier == 1 else 250_000
        unit = "kWh"
        if sid == "S14":                       # S4 TRAP: PolyChem reports MWh but labels the column kWh
            energy_kwh = 250
        emissions.append({"supplier_id": sid, "energy_reported": energy_kwh, "unit_reported": unit,
                          "energy_source": source, "factor_kg_per_kwh": factors[source],
                          "source_changed": "2026-09" if sid == "S03" else ""})   # S4: Folien KG switched to coal in September
    emissions = pd.DataFrame(emissions)

    esg_docs = pd.DataFrame([
        ("DOC-01", "S11", "questionnaire", "Formosa Microparts: we source tin solder from Bangka Tin Works. "
         "We have no audit of the smelter's labour practices."),
        ("DOC-02", "S21", "ngo report", "Fair Supply Watch: workers at Bangka smelters report withheld passports and "
         "unpaid overtime, which are indicators of forced labour."),
        ("DOC-03", "S03", "questionnaire", "Folien KG: since September 2026 our new extrusion line runs on electricity "
         "from our own coal-fired power unit."),
        ("DOC-04", "S05", "questionnaire", "Elbe Steel: 100 percent renewable electricity since 2025, certified."),
        ("DOC-05", "S02", "questionnaire", "Lager AG: no human-rights issues known. Financial statements available on request."),
        ("DOC-06", "S04", "questionnaire", "Stahl Nord: nickel bought from Alpen Nickel and from the trader Ural Metallurg Trading."),
    ], columns=["doc_id", "supplier_id", "kind", "text"])

    commodities = pd.DataFrame([{"month": m.strftime("%Y-%m"), "steel": 100 + 1.5 * i, "copper": 100 + 3 * i,
                                 "tin": 100 + (12 * (i - 7) if i >= 8 else 0) + i, "resin": 100 - i, "energy": 100 + 2 * (i % 4)}
                                for i, m in enumerate(MONTHS)])

    # Mitigation options: what we could do, what it costs, how much expected loss it removes.
    mitigations = pd.DataFrame([
        ("M01", "C-12", "Qualify a second chip source for Kontakt GmbH", 85_000, 210_000),
        ("M02", "C-12", "Buy 15 days of extra C-12 stock now (air freight)", 38_000, 150_000),
        ("M03", "SB-12-SET", "Qualify a second bearing supplier", 60_000, 120_000),
        ("M04", "SB-12-SET", "Keep 2 spare bearing sets in stock", 1_000, 25_000),
        ("M05", "C-12", "Require an audit of the tin smelter (LkSG)", 12_000, 40_000),
        ("M06", "S-1", "Stop buying through Ural Metallurg (sanctions)", 4_000, 90_000),
        ("M07", "F-3", "Shift more film volume to Westpack (renewable power)", 6_000, 15_000),
        ("M08", "M-7", "Second source for drive motors", 140_000, 70_000),
    ], columns=["mitigation_id", "component", "action", "cost_eur", "risk_reduction_eur"])

    ground_truth = pd.DataFrame([
        ("S1", "risk", "S11", "disruption"), ("S2", "risk", "S02", "financial"), ("S3", "risk", "S21", "esg"),
        ("S4", "risk", "S03", "emissions"), ("S4-trap", "data_error", "S14", "unit"), ("S5", "risk", "S22", "sanctions"),
        ("T1", "ignore", "N07", "name-alike"), ("T2", "ignore", "N08", "unconfirmed"), ("T3", "ignore", "H02", "too far"),
        ("T4", "ignore", "N09", "stale"),
    ], columns=["story", "label", "subject", "kind"])

    return {"suppliers": suppliers, "components": components, "products": products, "news": news, "hazards": hazards,
            "ports": ports, "sanctions": sanctions, "credit": credit, "emissions": emissions, "esg_docs": esg_docs,
            "commodities": commodities, "mitigations": mitigations, "ground_truth": ground_truth}


TABLES = ["suppliers", "components", "products", "news", "hazards", "ports", "sanctions", "credit", "emissions",
          "esg_docs", "commodities", "mitigations", "ground_truth"]


def ensure_data_exists() -> None:
    """Create the CSV files if ANY is missing (checking only one file missed a half-written folder)."""
    if all((config.DATA_DIR / f"{name}.csv").exists() for name in TABLES):
        return
    for name, table in generate().items():
        table.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    """Read one table (created on first use). keep_default_na=False keeps empty text as '' instead of NaN."""
    ensure_data_exists()
    return pd.read_csv(config.DATA_DIR / f"{name}.csv", keep_default_na=False)


if __name__ == "__main__":
    for table_name, table in generate().items():
        table.to_csv(config.DATA_DIR / f"{table_name}.csv", index=False)
        print(f"{table_name:13s} {len(table):4d} rows")
