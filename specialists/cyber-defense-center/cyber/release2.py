"""
release2.py
===========
CYBER DEFENSE CENTER, RELEASE 2: four features, all decided by code.

1. TABLETOP EXERCISE: a ransomware drill on the planning server in 4 steps ("injects"). The team picks an option
   per step; code scores it against the playbook and explains the better choice. Practice before it is real.
2. THREAT HUNTING IN PLAIN LANGUAGE: "show logins from new countries" -> a QUERY SPEC (table, filters, group by).
   Demo: pattern rules; live: the LLM fills the spec (structured output). CODE validates every table, column and
   operator against a whitelist and runs it READ-ONLY. "drop the table" or an unknown column is refused.
3. SELF-IMPROVING DETECTIONS: from a closed incident the system PROPOSES a new rule, then BACKTESTS it on 90 days of
   history: it must catch the incident AND stay quiet on approved work. A too-broad rule fails and is not offered.
   A person still approves every new rule.
4. PHISHING SCREENSHOTS: realistic email screenshots (PNG). Demo mode analyses the email's TEXT LAYER (what an email
   gateway sees: sender, link, words); live mode can send the screenshot to a vision model. Signs checked: a
   look-alike sender domain, urgency, a credential request, a QR code ("quishing"), a link that hides its target.
"""

from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

from cyber import config
from cyber.data_generator import load

# ===========================================================================
# 1. Tabletop exercise
# ===========================================================================
TABLETOP = [
    {"step": "09:10 The helpdesk reports encrypted files on the planning server.",
     "options": {"A": ("Isolate the server from the network now", 3), "B": ("Restart the server to see if it helps", 0),
                 "C": ("Wait for the IT manager to come back from lunch", 1)}, "why": "Isolate first: every minute spreads the encryption."},
    {"step": "09:40 The last good backup is 9 days old.",
     "options": {"A": ("Restore the 9-day-old backup and re-enter the plans", 3), "B": ("Pay the ransom to get the data back", 0),
                 "C": ("Try to decrypt with a tool from the internet", 1)}, "why": "Never pay; restore and rebuild. The old backup is why it takes 12 hours."},
    {"step": "11:00 Personal data may be affected.",
     "options": {"A": ("Inform the data protection officer: the 72-hour GDPR clock is running", 3), "B": ("Keep it quiet until it is clear", 0),
                 "C": ("Tell the customers first", 1)}, "why": "GDPR: report a personal-data breach to the authority within 72 hours."},
    {"step": "14:00 Line L3 has no production plan.",
     "options": {"A": ("Run L3 from the paper plan of last week and tell the customers", 3), "B": ("Stop all lines", 1),
                 "C": ("Let the shift guess what to produce", 0)}, "why": "Keep producing safely and tell the customers early."},
]


def score_tabletop(choices: list[str]) -> dict:
    points, feedback = 0, []
    for step, choice in zip(TABLETOP, choices):
        text, p = step["options"].get(choice, ("no answer", 0))
        best = max(step["options"].values(), key=lambda o: o[1])[0]
        points += p
        feedback.append({"step": step["step"], "chosen": text, "points": p, "best": best, "why": step["why"]})
    return {"score_pct": round(100 * points / (3 * len(TABLETOP))), "feedback": feedback}


# ===========================================================================
# 2. Threat hunting in plain language
# ===========================================================================
ALLOWED = {"logins": ["user", "country", "city", "result", "mfa", "source", "hour"],
           "network": ["src", "dst", "dst_zone", "service", "mb", "hour"],
           "data_access": ["user", "system", "records", "mb", "action", "personal_data", "hour"]}
OPERATORS = {"eq", "ne", "gt", "gte", "in"}


def plan_hunt(question: str) -> dict:
    """Plain language -> a query spec (demo: patterns; live: the LLM would fill the same spec)."""
    q = question.lower()
    if "countr" in q or "abroad" in q:                 # "country" and "countries"
        return {"table": "logins", "filters": [["country", "ne", "DE"]], "group_by": "user"}
    if "night" in q:
        return {"table": "logins", "filters": [["hour", "gte", 22]], "group_by": "user"}
    if "upload" in q or "large" in q:
        return {"table": "network", "filters": [["mb", "gt", 1000]], "group_by": "src"}
    if "personal data" in q or "export" in q:
        return {"table": "data_access", "filters": [["personal_data", "eq", True]], "group_by": "user"}
    return {"table": question.split()[0], "filters": [], "group_by": ""}        # unknown: validation will refuse it


def validate(spec: dict) -> list[str]:
    problems = []
    if spec["table"] not in ALLOWED:
        return [f"table '{spec['table']}' is not allowed"]
    for column, op, _ in spec["filters"]:
        if column not in ALLOWED[spec["table"]]:
            problems.append(f"column '{column}' is not allowed")
        if op not in OPERATORS:
            problems.append(f"operator '{op}' is not allowed")
    if spec["group_by"] and spec["group_by"] not in ALLOWED[spec["table"]]:
        problems.append(f"group by '{spec['group_by']}' is not allowed")
    return problems


def run_hunt(question: str) -> dict:
    spec = plan_hunt(question)
    problems = validate(spec)
    if problems:
        return {"spec": spec, "refused": problems, "result": pd.DataFrame()}
    data = load(spec["table"]).copy()
    data["hour"] = pd.to_datetime(data["time"]).dt.hour
    for column, op, value in spec["filters"]:
        col = data[column].astype(str).str.lower().eq(str(value).lower()) if isinstance(value, bool) else data[column]
        data = data[{"eq": col == value if not isinstance(value, bool) else col, "ne": col != value, "gt": col > value,
                     "gte": col >= value, "in": col.isin(value if isinstance(value, list) else [value])}[op]]
    result = data.groupby(spec["group_by"]).size().reset_index(name="events").sort_values("events", ascending=False) if spec["group_by"] else data
    return {"spec": spec, "refused": [], "result": result.head(20)}


# ===========================================================================
# 3. Self-improving detections
# ===========================================================================
def ot_history(days: int = 90, seed: int = 4) -> pd.DataFrame:
    """90 days of OT commands: routine reads, APPROVED setpoint changes in maintenance windows, and the incident."""
    rng = np.random.default_rng(seed)
    rows = []
    for d in pd.date_range("2026-08-03", periods=days, freq="D"):
        rows.append({"time": d + pd.Timedelta(hours=10), "user": "s.braun", "command": "read_status", "in_window": True, "label": "normal"})
        if d.weekday() == 5 and rng.random() < 0.6:                       # approved Saturday maintenance
            rows.append({"time": d + pd.Timedelta(hours=9), "user": "s.braun", "command": "write_setpoint", "in_window": True, "label": "approved work"})
    rows.append({"time": pd.Timestamp("2026-10-27 22:48"), "user": "ext_lager_service", "command": "write_setpoint", "in_window": False, "label": "attack"})
    return pd.DataFrame(rows)


CANDIDATE_RULES = [
    {"name": "Any setpoint change", "conditions": [["command", "eq", "write_setpoint"]]},
    {"name": "Setpoint change outside a maintenance window", "conditions": [["command", "eq", "write_setpoint"], ["in_window", "eq", False]]},
]


def backtest(rule: dict) -> dict:
    h = ot_history()
    hit = pd.Series(True, index=h.index)
    for column, op, value in rule["conditions"]:
        hit &= (h[column] == value) if op == "eq" else (h[column] != value)
    fired = h[hit]
    catches = int((fired["label"] == "attack").sum())
    false = int((fired["label"] != "attack").sum())
    return {"rule": rule["name"], "catches_incident": catches == 1, "false_alarms_90_days": false,
            "offer_to_analyst": catches == 1 and false == 0}


def propose_rules() -> pd.DataFrame:
    return pd.DataFrame([backtest(r) for r in CANDIDATE_RULES])


# ===========================================================================
# 4. Phishing screenshots
# ===========================================================================
EMAILS = [
    {"id": "PH-1", "sender": "it-support@werknord-it.com", "subject": "Your password expires today",
     "body": "Your password expires in 2 hours. Log in now to keep your account: https://werknord-login.example", "display_link": "werknord.de/login"},
    {"id": "PH-2", "sender": "mfa@werknord.de.secure-mail.example", "subject": "Re-activate MFA",
     "body": "Scan the QR code below with your phone to re-activate MFA immediately. [QR CODE]", "display_link": ""},
    {"id": "PH-3", "sender": "kantine@werknord.de", "subject": "Menu next week",
     "body": "Here is the canteen menu for next week. Enjoy your meal!", "display_link": ""},
]
REAL_DOMAIN = "werknord.de"


def render_screenshot(email: dict, folder: Path | None = None) -> Path:
    """Draw a simple email client screenshot (PNG) with Pillow."""
    from PIL import Image, ImageDraw
    folder = folder or config.STORAGE_DIR
    img = Image.new("RGB", (720, 300), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 720, 44], fill=(32, 41, 58))
    draw.text((16, 14), "Werk Nord Mail", fill="white")
    draw.text((16, 60), f"From: {email['sender']}", fill="black")
    draw.text((16, 84), f"Subject: {email['subject']}", fill="black")
    y = 120
    for line in [email["body"][i:i + 90] for i in range(0, len(email["body"]), 90)]:
        draw.text((16, y), line, fill="black"); y += 22
    if "[QR CODE]" in email["body"]:
        for i in range(8):
            for j in range(8):
                if (i * 3 + j * 5) % 3 == 0:
                    draw.rectangle([560 + i * 12, 150 + j * 12, 571 + i * 12, 161 + j * 12], fill="black")
    path = folder / f"{email['id']}.png"
    img.save(path)
    return path


def analyse_email(email: dict) -> dict:
    domain = email["sender"].split("@")[1]
    lookalike = domain != REAL_DOMAIN and (SequenceMatcher(None, domain, REAL_DOMAIN).ratio() > 0.6 or REAL_DOMAIN in domain)
    text = (email["subject"] + " " + email["body"]).lower()
    signs = {"look-alike sender domain": lookalike,
             "urgency": any(w in text for w in ["today", "immediately", "2 hours", "now"]),
             "asks for login or MFA": any(w in text for w in ["log in", "password", "mfa"]),
             "QR code (quishing)": "qr code" in text,
             "link hides its target": bool(email["display_link"]) and email["display_link"] not in email["body"]}
    score = sum(signs.values())
    return {"id": email["id"], "signs": [k for k, v in signs.items() if v], "score": score,
            "verdict": "phishing" if score >= 3 else "suspicious" if score == 2 else "looks fine"}


def evaluate() -> dict:
    t = score_tabletop(["A", "A", "A", "A"])
    rules = propose_rules().set_index("rule")
    verdicts = {e["id"]: analyse_email(e)["verdict"] for e in EMAILS}
    return {"Tabletop: playbook answers score 100 %": t["score_pct"] == 100,
            "Tabletop: paying the ransom scores 0": score_tabletop(["A", "B"])["feedback"][1]["points"] == 0,
            "Hunt: foreign logins found": len(run_hunt("show logins from other countries")["result"]) > 0,
            "Hunt: unsafe request refused": bool(run_hunt("drop the logins table")["refused"]),
            "Detection: too-broad rule fails the backtest": not rules.loc["Any setpoint change", "offer_to_analyst"],
            "Detection: precise rule catches the attack, 0 false alarms": bool(rules.loc["Setpoint change outside a maintenance window", "offer_to_analyst"]),
            "Phishing: both fakes caught, canteen mail fine": verdicts == {"PH-1": "phishing", "PH-2": "phishing", "PH-3": "looks fine"}}
