"""
release2.py
===========
SUPPLY CHAIN TOWER, RELEASE 2 (code decides; the AI only writes text).

1. LIVE NEWS IN THE PIPELINE: items fetched from GDELT (live_data.py) go through the SAME checks as planted news:
   fresh, about OUR supplier (name AND country), confirmed by a second source. Tests use fake fetched items.
2. SUPPLIER OUTREACH: the tower drafts a status request to every red supplier; a person approves before anything is
   sent; replies are read by code (a restart DATE updates the time to recover; no reply after 2 days = escalate).
3. WORKING CAPITAL vs SAFETY STOCK: extra days of stock cost money (cost of capital + storage) but shrink the
   expected loss of a disruption. For each component we pick the number of extra days with the best net value.
4. CONFLICT MINERALS (3TG: tin, tantalum, tungsten, gold): which raw materials in our chain are 3TG, which smelter
   supplies them, and is that smelter on the conformant list? (The list here is SYNTHETIC; real programmes publish
   their own lists, check them.)
"""

import re

import pandas as pd

from scrt import config
from scrt.data_generator import load
from scrt.network import path_to_products, resilience
from scrt.risk_scores import supplier_scores
from scrt.verification import _structured_confirmations, resolve

# ===========================================================================
# 1. Live news through the same verification
# ===========================================================================
def verify_external(items: list[dict]) -> pd.DataFrame:
    """items: {"title", "outlet", "date", "mentioned_name", "country", "topic"} (live_data.fetch_news plus the entity and topic
    fields that the news classifier adds)."""
    today = pd.Timestamp(config.TODAY)
    planted = load("news")
    rows = []
    for it in items:
        ids, similarity = resolve(it["mentioned_name"], it["country"])
        age = (today - pd.Timestamp(it["date"])).days
        if age > config.NEWS_MAX_AGE_DAYS:
            status = "stale"
        elif not ids:
            status = "not our supplier"
        else:
            # A second article only CONFIRMS if it reports the same KIND of event (topic). Without this, a rumour about a
            # fire at Elbe Steel was "confirmed" by an article about Elbe Steel's new solar roof.
            others = [n for n in planted.itertuples() if n.outlet != it["outlet"] and n.topic == it.get("topic")
                      and set(resolve(n.mentioned_name, n.country)[0]) & set(ids)
                      and abs((pd.Timestamp(n.date) - pd.Timestamp(it["date"])).days) <= config.CONFIRM_WINDOW_DAYS]
            others += [o for o in items if o is not it and o["outlet"] != it["outlet"] and o.get("topic") == it.get("topic")
                       and set(resolve(o["mentioned_name"], o["country"])[0]) & set(ids)]
            # The SAME structured second sources as planted news (credit agency, weather, ports, sanctions). The first
            # version only counted other news, so a live item confirmed by a credit downgrade stayed "unconfirmed".
            structured = [c for sid in ids for c in _structured_confirmations(sid, pd.Timestamp(it["date"]))]
            status = "verified" if others or structured else "unconfirmed"
        rows.append({**it, "suppliers": "|".join(ids), "name_match": similarity, "status": status})
    return pd.DataFrame(rows)


# ===========================================================================
# 2. Supplier outreach
# ===========================================================================
REPLIES = {   # SIMULATED replies (in reality: the mailbox)
    "Formosa Microparts": "Production restarts on 2026-11-09 after the flood damage is repaired.",
    "Lager AG": None,                                                     # no reply
    "Bangka Tin Works": "We are reviewing the report and will share an audit plan.",
}


def outreach_drafts() -> pd.DataFrame:
    red = supplier_scores().query("light == 'red'")
    return pd.DataFrame([{"supplier": r.name, "to": f"quality@{r.name.lower().split()[0]}.example",
                          "subject": "Werk Nord: status request", "body": f"Dear {r.name} team, our monitoring shows a {r.main_driver} risk. "
                          "Could you confirm your current delivery status and expected recovery date?", "needs_approval": True} for r in red.itertuples()])


def read_replies(today: str = "2026-11-05") -> pd.DataFrame:
    rows = []
    for supplier, text in REPLIES.items():
        sid = load("suppliers").set_index("name").loc[supplier, "supplier_id"]
        if text is None:
            rows.append({"supplier": supplier, "reply": "", "action": "no reply after 2 days: escalate to the buyer", "new_ttr_days": None})
            continue
        date = re.search(r"\d{4}-\d{2}-\d{2}", text)
        if date:
            new_ttr = (pd.Timestamp(date.group()) - pd.Timestamp(config.TODAY)).days
            r = resilience(sid)
            rows.append({"supplier": supplier, "reply": text, "action": f"time to recover updated: {r['ttr_days']} -> {new_ttr} days",
                         "new_ttr_days": new_ttr})
        else:
            rows.append({"supplier": supplier, "reply": text, "action": "no date given: follow up in 1 week", "new_ttr_days": None})
    return pd.DataFrame(rows)


# ===========================================================================
# 3. Working capital vs safety stock
# ===========================================================================
HOLDING_PCT = 12.0                  # yearly: 8 % cost of capital + 4 % storage and handling (assumption)
DISRUPTION_CHANCE = 0.15            # chance per year that the critical supplier is disrupted (assumption)


def safety_stock() -> pd.DataFrame:
    rows = []
    weekly = load("products").set_index("product")["weekly_revenue_eur"]
    for c in load("components").itertuples():
        tier1 = load("suppliers").query("tier == 1 and supplies == @c.component")
        worst = max((resilience(s) for s in tier1["supplier_id"]), key=lambda r: r["gap_days"])
        daily_revenue = sum(weekly[p] for p in c.used_in.split("|")) / 7
        daily_value = daily_revenue * 0.55                                   # material share of revenue (assumption)
        best = (0, 0.0)
        for extra in range(0, 31):
            cost = extra * daily_value * HOLDING_PCT / 100
            avoided = min(extra, worst["gap_days"]) * daily_revenue * DISRUPTION_CHANCE
            if avoided - cost > best[1]:
                best = (extra, avoided - cost)
        rows.append({"component": c.component, "gap_days": worst["gap_days"], "extra_days": best[0],
                     "extra_stock_eur": round(best[0] * daily_value), "net_value_eur_per_year": round(best[1])})
    return pd.DataFrame(rows).sort_values("net_value_eur_per_year", ascending=False)


# ===========================================================================
# 4. Conflict minerals (3TG)
# ===========================================================================
THREE_TG = {"tin for solder": "tin", "wafers": "tantalum", "copper ore": "", "rare-earth oxide": ""}
CONFORMANT_SMELTERS = {"Bangka Tin Works": "no"}                      # SYNTHETIC list ("yes" / "no"; anything else = "unknown")


def conflict_minerals() -> pd.DataFrame:
    s = load("suppliers")
    rows = []
    for r in s.itertuples():
        mineral = THREE_TG.get(r.supplies, "")
        if mineral:
            rows.append({"supplier": r.name, "tier": r.tier, "mineral": mineral, "country": r.country,
                         "conformant": CONFORMANT_SMELTERS.get(r.name, "unknown"), "reaches": " -> ".join(path_to_products(r.supplier_id))})
    return pd.DataFrame(rows)


def evaluate() -> dict:
    items = [{"title": "Lager AG misses bank deadline", "outlet": "Live Wire", "date": "2026-11-01", "mentioned_name": "Lager AG", "country": "DE", "topic": "financial"},
             {"title": "Kontakt Systems AG expands", "outlet": "Live Wire", "date": "2026-11-02", "mentioned_name": "Kontakt Systems AG", "country": "CH",
              "topic": "financial"}]
    live = verify_external(items).set_index("mentioned_name")
    replies = read_replies().set_index("supplier")
    stock = safety_stock().set_index("component")
    cm = conflict_minerals().set_index("supplier")
    return {"Live: Lager AG item confirmed by planted news": live.loc["Lager AG", "status"] == "verified",
            "Live: name-alike company rejected": live.loc["Kontakt Systems AG", "status"] == "not our supplier",
            "Outreach: every red supplier gets a draft needing approval": outreach_drafts()["needs_approval"].all(),
            "Outreach: Formosa's restart date updates TTR": replies.loc["Formosa Microparts", "new_ttr_days"] == 6,
            "Outreach: no reply is escalated": "escalate" in replies.loc["Lager AG", "action"],
            "Working capital: extra C-12 stock pays off": stock.loc["C-12", "extra_days"] > 0,
            "Working capital: no extra stock where there is no gap": stock[stock["gap_days"] == 0]["extra_days"].eq(0).all(),
            "Conflict minerals: Bangka tin smelter not conformant": cm.loc["Bangka Tin Works", "conformant"] == "no"}
