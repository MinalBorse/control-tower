"""
i18n.py
=======
A GERMAN INTERFACE for the main labels: the navigation, the page titles and the sidebar.

How it works: every label stays in English inside the code (so the logic never changes); t(text) returns the
German version when the user picked "Deutsch", and the English text when no translation exists. Data, charts and
the copilots' findings stay in English (they come from the copilots); translating those is the next step.
"""

import streamlit as st

GERMAN = {
    # navigation and page titles
    "Overview": "Übersicht", "My view": "Meine Sicht", "Intelligence": "Analysen", "Scenarios": "Szenarien",
    "Meeting mode": "Meeting-Modus", "Morning briefing": "Morgenbericht", "Departments": "Abteilungen",
    "Company review": "Unternehmens-Review", "Specialist copilots": "Fach-Copiloten", "Governance (GRC)": "Governance (GRC)",
    "Governance, risk and compliance": "Governance, Risiko und Compliance", "Processes": "Prozesse", "What-if": "Was-wäre-wenn",
    "What if...?": "Was wäre, wenn ...?", "Action follow-up": "Maßnahmen-Nachverfolgung", "Early warnings": "Frühwarnungen",
    "Cause chains": "Ursachenketten", "Investigate": "Untersuchen", "Approvals": "Freigaben",
    "Finance & controlling": "Finanzen & Controlling", "Stock & pallets": "Bestand & Paletten", "Operations": "Betrieb",
    "Ask the supervisor": "Den Supervisor fragen", "Brief": "Management-Bericht", "Action log": "Maßnahmen-Protokoll",
    "Evaluation": "Evaluierung", "About": "Über das Projekt", "Shared calendar": "Gemeinsamer Kalender",
    "Ask by voice": "Per Sprache fragen", "Lessons learned": "Lessons Learned",
    # sidebar
    "Language": "Sprache", "Demo mode: rules and code, no API key needed.": "Demo-Modus: Regeln und Code, kein API-Schlüssel nötig.",
    "Signed in as (simulated)": "Angemeldet als (simuliert)",
}


def language() -> str:
    return st.session_state.get("language", "English")


def t(text: str) -> str:
    """The German label if the user chose Deutsch and a translation exists; otherwise the English text."""
    return GERMAN.get(text, text) if language() == "Deutsch" else text
