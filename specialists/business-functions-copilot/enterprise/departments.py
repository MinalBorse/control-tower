"""
departments.py
==============
The DEPARTMENT FRAMEWORK: every department is described ONCE, as data.
From this description the copilot builds everything else automatically:
scores, warnings, tools, a dedicated agent per department, and the MCP server.

Adding a new department = adding one entry below. No new code.

Each KPI has: label, unit, target, floor, "higher" (True if higher is better),
and its value in October weeks 1-4. The score of a KPI is 100 at the target,
0 at the floor, and a straight line in between (same rule as the Control Tower).

The weekly values contain PLANTED STORIES that continue the Werk Nord timeline
(see STORIES at the bottom). Healthy KPIs are planted too, so the evaluation can
check that the rules do NOT warn about them.
"""

DEPARTMENTS = {
    "marketing": {
        "name": "Marketing", "division": "commercial", "owner": "head of marketing",
        "kpis": {
            "leads": {"label": "Leads per week", "unit": "", "target": 120, "floor": 60, "higher": True, "values": [150, 140, 95, 80]},
            "cost_per_lead": {"label": "Cost per lead", "unit": "€", "target": 60, "floor": 120, "higher": False, "values": [52, 58, 88, 104]},
            "pipeline": {"label": "Campaign pipeline", "unit": "k€", "target": 300, "floor": 100, "higher": True, "values": [420, 380, 260, 210]},
            "spend_vs_budget": {"label": "Spend vs budget", "unit": "%", "target": 100, "floor": 130, "higher": False, "values": [95, 102, 118, 126]},
        },
        "notes": {1: "The P-H 'Project Solutions' campaign started. Hartmann downloaded the P-H project guide and asked for a quote.",
                  3: "Campaign budget extended without approval; lead quality dropping.",
                  4: "Hartmann's 600 P-H project order was closed from the campaign lead."},
        "playbook": ["Hand project leads to production planning before promising delivery dates",
                     "Stop campaign spend above budget until the board approves it"],
    },
    "rd": {
        "name": "R&D", "division": "corporate", "owner": "head of R&D",
        "kpis": {
            "milestones_on_time": {"label": "Milestones on time", "unit": "%", "target": 90, "floor": 50, "higher": True, "values": [100, 80, 60, 55]},
            "open_ecr": {"label": "Open engineering change requests", "unit": "", "target": 5, "floor": 15, "higher": False, "values": [4, 5, 7, 11]},
            "spend_vs_budget": {"label": "R&D spend vs budget", "unit": "%", "target": 100, "floor": 120, "higher": False, "values": [100, 99, 101, 100]},
            "prototype_pass": {"label": "Prototype test pass rate", "unit": "%", "target": 90, "floor": 60, "higher": True, "values": [90, 92, 89, 91]},
        },
        "notes": {2: "Two engineers were pulled into the M-05 root-cause analysis.",
                  3: "Project P-J milestone 'pilot series' slipped by two weeks.",
                  4: "New ECR: longer-life cutting insert for P-E housings after the scrap in week 3."},
        "playbook": ["Protect R&D capacity: use maintenance experts for breakdown analysis",
                     "Prioritise the insert ECR, it removes a scrap cause"],
    },
    "quality": {
        "name": "Quality", "division": "operations", "owner": "quality manager",
        "kpis": {
            "scrap_rate": {"label": "Scrap rate", "unit": "%", "target": 0.6, "floor": 2.0, "higher": False, "values": [0.5, 0.6, 1.9, 0.8]},
            "complaints": {"label": "Customer complaints", "unit": "", "target": 2, "floor": 8, "higher": False, "values": [1, 4, 5, 6]},
            "first_pass_yield": {"label": "First pass yield", "unit": "%", "target": 97, "floor": 90, "higher": True, "values": [98, 97, 92, 96]},
        },
        "notes": {3: "L2: burrs on P-E housings, worn cutting insert, 210 parts scrapped.",
                  4: "Complaints from Becker, Schulz and Fischer about short and late deliveries."},
        "playbook": ["Fixed tool-change interval for cutting inserts", "First-part inspection after every tool change"],
    },
    "hr": {
        "name": "HR", "division": "corporate", "owner": "HR manager",
        "kpis": {
            "overtime_hours": {"label": "Overtime hours", "unit": "h", "target": 400, "floor": 1000, "higher": False, "values": [380, 610, 520, 940]},
            "absence_rate": {"label": "Absence rate", "unit": "%", "target": 4, "floor": 8, "higher": False, "values": [3.8, 4.1, 4.5, 6.2]},
            "open_positions": {"label": "Open positions", "unit": "", "target": 3, "floor": 10, "higher": False, "values": [4, 4, 3, 4]},
            "training_hours": {"label": "Training hours", "unit": "h", "target": 120, "floor": 40, "higher": True, "values": [130, 90, 70, 60]},
        },
        "notes": {2: "Overtime for the 12-hour M-05 repair.",
                  4: "Night-shift overtime on L3 for the Hartmann rush order; trainings cancelled; absence rising."},
        "playbook": ["Cap overtime per person per week", "Reschedule the cancelled trainings"],
    },
    "ehs": {
        "name": "Health & Safety", "division": "operations", "owner": "EHS manager",
        "kpis": {
            "lost_time_incidents": {"label": "Lost-time incidents", "unit": "", "target": 0, "floor": 2, "higher": False, "values": [0, 0, 0, 0]},
            "near_misses": {"label": "Near misses", "unit": "", "target": 1, "floor": 5, "higher": False, "values": [1, 1, 2, 4]},
            "safety_walks": {"label": "Safety walks done", "unit": "%", "target": 100, "floor": 60, "higher": True, "values": [100, 90, 75, 70]},
        },
        "notes": {4: "Near miss on L3: a forklift driver in the 11th hour of an overtime shift nearly hit a colleague."},
        "playbook": ["No forklift work after 10 hours on shift", "Restart the weekly safety walks"],
    },
    "energy": {
        "name": "Energy", "division": "operations", "owner": "energy manager",
        "kpis": {
            "kwh_per_unit": {"label": "Energy per unit", "unit": "kWh", "target": 1.10, "floor": 1.40, "higher": False, "values": [1.08, 1.29, 1.12, 1.18]},
            "energy_cost_vs_budget": {"label": "Energy cost vs budget", "unit": "%", "target": 100, "floor": 125, "higher": False, "values": [99, 112, 104, 109]},
            "co2_per_unit": {"label": "CO2 per unit", "unit": "kg", "target": 0.42, "floor": 0.55, "higher": False, "values": [0.41, 0.49, 0.43, 0.45]},
        },
        "weekly_energy_budget_eur": 14000,
        "notes": {2: "L2 restart after the M-05 breakdown: machines idling and running hot for hours."},
        "playbook": ["Switch idle machines to standby during breakdowns"],
    },
    "procurement": {
        "name": "Procurement", "division": "supply_chain", "owner": "head of purchasing",
        "kpis": {
            "single_source_items": {"label": "Critical single-source items", "unit": "", "target": 1, "floor": 5, "higher": False, "values": [3, 3, 3, 3]},
            "contract_coverage": {"label": "Spend under contract", "unit": "%", "target": 90, "floor": 60, "higher": True, "values": [88, 89, 88, 89]},
            "savings_vs_target": {"label": "Savings vs target", "unit": "%", "target": 100, "floor": 50, "higher": True, "values": [96, 92, 85, 78]},
        },
        "notes": {1: "C-12 (Kontakt GmbH), F-3 film (Folien KG) and SB-12-SET (Lager AG) have only one qualified supplier.",
                  3: "Express purchases after the shortages are eating the savings."},
        "playbook": ["Qualify a second source for C-12", "Agree spare-part stock with Lager AG"],
    },
    "customer_service": {
        "name": "Customer Service", "division": "commercial", "owner": "customer service lead",
        "kpis": {
            "tickets": {"label": "Tickets per week", "unit": "", "target": 20, "floor": 60, "higher": False, "values": [18, 34, 41, 52]},
            "first_response_hours": {"label": "First response time", "unit": "h", "target": 4, "floor": 24, "higher": False, "values": [3.5, 6, 9, 14]},
            "csat": {"label": "Customer satisfaction", "unit": "%", "target": 90, "floor": 70, "higher": True, "values": [92, 86, 81, 76]},
        },
        "notes": {2: "Becker complains about half deliveries of P-E.",
                  4: "Fischer's complaint about late P-G stayed open for 6 days before anyone called back; escalated by Fischer purchasing."},
        "playbook": ["Call back key complaints within 24 hours", "Add a second agent while ticket volume is high"],
    },
    "it": {
        "name": "IT", "division": "corporate", "owner": "IT manager",
        "kpis": {
            "erp_uptime": {"label": "ERP uptime", "unit": "%", "target": 99.5, "floor": 97, "higher": True, "values": [99.9, 99.8, 99.7, 99.6]},
            "open_tickets": {"label": "Open IT tickets", "unit": "", "target": 30, "floor": 80, "higher": False, "values": [28, 31, 30, 33]},
            "phishing_click_rate": {"label": "Phishing test click rate", "unit": "%", "target": 3, "floor": 12, "higher": False, "values": [2.5, 4.0, 6.5, 9.0]},
        },
        "notes": {4: "More employees clicked the phishing test mail than ever; overtime teams skipped the awareness training."},
        "playbook": ["Repeat the phishing awareness training for all shifts"],
    },
}

DIVISIONS = {"operations": "Operations", "supply_chain": "Supply chain", "commercial": "Commercial", "corporate": "Corporate"}

# The answer key: KPIs that SHOULD raise a warning (everything else should stay quiet).
STORIES = {
    ("marketing", "leads"), ("marketing", "cost_per_lead"), ("marketing", "pipeline"), ("marketing", "spend_vs_budget"),
    ("rd", "milestones_on_time"), ("rd", "open_ecr"),
    ("quality", "scrap_rate"), ("quality", "complaints"), ("quality", "first_pass_yield"),
    ("hr", "overtime_hours"), ("hr", "absence_rate"), ("hr", "training_hours"),
    ("ehs", "near_misses"), ("ehs", "safety_walks"),
    ("energy", "kwh_per_unit"), ("energy", "energy_cost_vs_budget"), ("energy", "co2_per_unit"),
    ("procurement", "single_source_items"), ("procurement", "savings_vs_target"),
    ("customer_service", "tickets"), ("customer_service", "first_response_hours"), ("customer_service", "csat"),
    ("it", "phishing_click_rate"),
}
