"""
calendar_map.py
===============
ONE SHARED CALENDAR. The copilots were built separately, so their stories sit on their own dates (the Quality
Center's data covers July-September, the Cyber Defense Center the last week of October, the Treasury forecast the
next 13 weeks). Instead of rewriting every copilot's data, the tower MAPS each story onto the shared October 2026
calendar (weeks 1-4) used by the cause map, and says honestly when a story lies before or after October.
"""

import pandas as pd

WEEKS = {1: ("2026-10-05", "2026-10-11"), 2: ("2026-10-12", "2026-10-18"), 3: ("2026-10-19", "2026-10-25"), 4: ("2026-10-26", "2026-11-01")}

STORIES = [   # copilot, story, the copilot's own dates, tower week (or 'before' / 'ahead'), note
    ("Maintenance", "M-05 bearing breakdown", "October, day by day", "2", "same calendar"),
    ("Plan Adherence", "L2, L1, L3 miss their plans", "weeks 1-4 of October", "2-4", "same calendar"),
    ("OTIF", "Becker, Schulz, Fischer deliveries", "weeks 1-4 of October", "2-4", "same calendar"),
    ("Sales", "price, volume and mix effects", "October (month)", "4.5", "the month total is shown after week 4"),
    ("Finance & Logistics", "Becker blocks payments", "October", "4.5", "month end"),
    ("Business Functions", "overtime, near miss, phishing rate", "weeks 1-4 of October", "1-4", "same calendar"),
    ("Cyber Defense Center", "phishing, ransomware, supplier OT access", "26 Oct - 1 Nov 2026", "4", "the attack week IS week 4"),
    ("Supply Chain Tower", "typhoon at Kaohsiung", "31 Oct - 3 Nov 2026", "4 and ahead", "the risk lies ahead"),
    ("Quality & Service Center", "worn cutting insert on L2", "July-September 2026 (60 days)", "before", "the drift began before October; its scrap shows in week 3"),
    ("Order-to-Cash", "the loss-making rush order", "October 2026", "2", "order on 12 October"),
    ("Process Suite", "January overload, attrition", "Nov 2026 - Mar 2027", "ahead", "a forecast, not a past event"),
    ("Customer Service Agent", "Fischer asks why P-G is late", "early November", "ahead", "follows the week-4 delivery"),
    ("Treasury", "cash below the buffer", "13 weeks from 2 Nov 2026", "ahead (week 8)", "a forecast"),
    ("ESG & CSRD", "green-certificate claim", "January-October 2026", "year to date", "an annual figure"),
    ("Legal", "Nordlog notice deadline", "15 Nov 2026", "ahead", "a deadline"),
    ("Tax", "October VAT return", "due 10 Nov 2026", "ahead", "a deadline"),
    ("Engineering & PLM", "ECR-302 waiting", "since 13 Oct 2026", "2-4", "same calendar"),
    ("Energy", "flexible loads", "a typical working day", "every week", "a recurring pattern"),
    ("Strategy", "2026 key results", "January-October 2026", "year to date", "progress against the year"),
]


def shared_calendar() -> pd.DataFrame:
    # tower_week is always TEXT ("2", "2-4", "ahead"): a column mixing numbers and text cannot be displayed
    return pd.DataFrame(STORIES, columns=["copilot", "story", "copilot_dates", "tower_week", "note"]).astype({"tower_week": str})
