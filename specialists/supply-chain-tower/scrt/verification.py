"""
verification.py
===============
CAN WE TRUST THIS NEWS? Three checks before any news item may raise a risk (code only).

1. FRESHNESS      older than NEWS_MAX_AGE_DAYS = "stale" (old news re-shared, trap T4)
2. ENTITY         does the article really mean OUR supplier?  We compare the name with every supplier
                  (difflib similarity >= NAME_MATCH_MIN) AND the country must match.
                  "Kontakt Systems AG" in Switzerland is NOT "Kontakt GmbH" in Germany (trap T1).
                  A city name (e.g. "Kaohsiung") resolves to the suppliers located there.
3. CONFIRMATION   a second INDEPENDENT source within CONFIRM_WINDOW_DAYS:
                  another outlet, an NGO report, a weather alert near the supplier, a port closure,
                  a credit downgrade, or the sanctions list. One blog alone is "unconfirmed" (trap T2).

WHY so strict? Acting on false news costs money (needless air freight, an upset supplier).
LLMs are good at reading news, but they cannot know if it is true. Code checks the facts.
"""

from difflib import SequenceMatcher
from functools import lru_cache

import numpy as np
import pandas as pd

from scrt import config
from scrt.data_generator import load

RATING_SCALE = ["AAA", "AA", "A", "BBB", "BB", "B", "CCC"]


def km(lat1, lon1, lat2, lon2) -> float:
    """Distance on Earth in km (haversine formula)."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return float(6371 * 2 * np.arcsin(np.sqrt(a)))


def resolve(name: str, country: str) -> tuple[list[str], float]:
    """Which of our suppliers does this name mean? Returns (supplier ids, best similarity)."""
    suppliers = load("suppliers")
    by_city = suppliers[(suppliers["city"].str.lower() == name.lower()) & (suppliers["country"] == country)]
    if len(by_city):                                           # a place name: everyone located there
        return by_city["supplier_id"].tolist(), 1.0
    scores = [(SequenceMatcher(None, name.lower(), row.name.lower()).ratio(), row.supplier_id, row.country)
              for row in suppliers.itertuples()]
    best, sid, sup_country = max(scores)
    if best >= config.NAME_MATCH_MIN and sup_country == country:
        return [sid], round(best, 2)
    return [], round(best, 2)                                  # similar name, but not our supplier


def _structured_confirmations(supplier_id: str, day: pd.Timestamp) -> list[str]:
    """Independent NON-news evidence about this supplier near this day."""
    suppliers = load("suppliers").set_index("supplier_id")
    s = suppliers.loc[supplier_id]
    found = []
    window = pd.Timedelta(days=config.CONFIRM_WINDOW_DAYS)
    for h in load("hazards").itertuples():
        if abs(pd.Timestamp(h.date) - day) <= window and km(h.lat, h.lon, s["lat"], s["lon"]) <= h.radius_km:
            found.append(f"weather alert {h.hazard_id} ({h.type}, {km(h.lat, h.lon, s['lat'], s['lon']):.0f} km away)")
    for p in load("ports").itertuples():
        if p.port == s["city"] and p.delay_days >= 3:
            found.append(f"port {p.port}: {p.status} ({p.delay_days} days delay)")
    credit = load("credit")
    mine = credit[credit["supplier_id"] == supplier_id].sort_values("month")
    if len(mine) >= 4:
        now, before = RATING_SCALE.index(mine["rating"].iloc[-1]), RATING_SCALE.index(mine["rating"].iloc[-4])
        if now > before and now >= RATING_SCALE.index("BB"):
            found.append(f"credit agency: rating fell from {mine['rating'].iloc[-4]} to {mine['rating'].iloc[-1]}")
    for row in load("sanctions").itertuples():
        if row.name == s["name"]:
            found.append(f"sanctions list: {row.reason}, listed {row.listed_on}")
    return found


@lru_cache(maxsize=1)
def _verified_cached() -> tuple:
    news = load("news")
    today = pd.Timestamp(config.TODAY)
    rows = []
    for item in news.itertuples():
        day = pd.Timestamp(item.date)
        ids, similarity = resolve(item.mentioned_name, item.country)
        if (today - day).days > config.NEWS_MAX_AGE_DAYS:
            status, evidence = "stale", f"{(today - day).days} days old"
        elif not ids:
            status, evidence = "not our supplier", f"best name match {similarity} or different country"
        else:
            others = []
            for other in news.itertuples():                    # a DIFFERENT outlet about the same supplier
                if other.outlet != item.outlet and abs(pd.Timestamp(other.date) - day) <= pd.Timedelta(days=config.CONFIRM_WINDOW_DAYS):
                    other_ids, _ = resolve(other.mentioned_name, other.country)
                    if set(other_ids) & set(ids):
                        others.append(f"{other.outlet} ({other.news_id})")
            structured = [c for sid in ids for c in _structured_confirmations(sid, day)]
            confirmations = others + structured
            status = "verified" if confirmations else "unconfirmed"
            evidence = "; ".join(confirmations) or "no second source"
        rows.append({"news_id": item.news_id, "date": item.date, "outlet": item.outlet, "title": item.title,
                     "topic": item.topic, "suppliers": "|".join(ids), "name_match": similarity, "status": status,
                     "evidence": evidence})
    return (pd.DataFrame(rows),)


def verified_news() -> pd.DataFrame:
    return _verified_cached()[0].copy()


def verified_events() -> pd.DataFrame:
    """Verified news exploded to one row per affected supplier."""
    news = verified_news()
    news = news[news["status"] == "verified"].copy()
    news["supplier_id"] = news["suppliers"].str.split("|")
    return news.explode("supplier_id")


def hazard_exposure() -> pd.DataFrame:
    """Every hazard and the distance to the nearest supplier (exposed = inside the hazard radius)."""
    suppliers = load("suppliers")
    rows = []
    for h in load("hazards").itertuples():
        distances = [(km(h.lat, h.lon, s.lat, s.lon), s.supplier_id, s.name) for s in suppliers.itertuples()]
        nearest, sid, name = min(distances)
        rows.append({"hazard_id": h.hazard_id, "type": h.type, "area": h.area, "nearest_supplier": name,
                     "distance_km": round(nearest), "radius_km": h.radius_km, "exposed": nearest <= h.radius_km})
    return pd.DataFrame(rows)
