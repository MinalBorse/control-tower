"""
ui.py
=====
Small HTML building blocks for a professional look (used by app.py).

Design idea: the ANDON signal tower. Factories put a green / amber / red stack light on
machines; here every health area gets its own tower in the dark header band. Typography
is Barlow / Barlow Condensed (in the spirit of industrial signage), loaded from Google
Fonts with normal system fonts as a fallback when offline.
"""

import html

import streamlit as st

COLOURS = {"green": "#2E8B57", "amber": "#D99A0B", "red": "#C0392B"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600&family=Barlow+Condensed:wght@500;600&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select {
  font-family: Barlow, 'Segoe UI', Arial, sans-serif !important; }
.block-container { padding-top: 1.6rem; max-width: 1320px; }
h1, h2, h3 { font-family: 'Barlow Condensed', 'Arial Narrow', Arial, sans-serif !important; font-weight: 600 !important;
  letter-spacing: 0.01em; color: #1C2429; }
section[data-testid="stSidebar"] { background: #1C2429; }
section[data-testid="stSidebar"] * { color: #DCE3E7 !important; }
section[data-testid="stSidebar"] .wn-brand { font-family: 'Barlow Condensed', Arial, sans-serif; font-size: 1.45rem;
  font-weight: 600; color: #FFFFFF !important; line-height: 1.1; margin-bottom: 0.2rem; }
section[data-testid="stSidebar"] .wn-sub { font-size: 0.85rem; color: #8FA0AA !important; margin-bottom: 1.2rem; }
section[data-testid="stSidebar"] div[role="radiogroup"] label { padding: 0.32rem 0.5rem; border-radius: 4px; }
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover { background: #2A353B; }

.wn-hero { background: #1C2429; border-radius: 6px; padding: 1.4rem 1.6rem; display: flex; gap: 2.2rem;
  align-items: stretch; margin-bottom: 1.2rem; flex-wrap: wrap; }
.wn-score { min-width: 210px; border-right: 1px solid #36434A; padding-right: 2rem; }
.wn-score .label { color: #8FA0AA; font-size: 0.95rem; }
.wn-score .value { font-family: 'Barlow Condensed', Arial, sans-serif; font-size: 4.6rem; font-weight: 600; line-height: 1; }
.wn-score .delta { color: #C5CED3; font-size: 0.95rem; margin-top: 0.35rem; }
.wn-andons { display: flex; gap: 1.15rem; flex: 1; justify-content: space-between; flex-wrap: wrap; }
.wn-andon { display: flex; flex-direction: column; align-items: center; min-width: 74px; }
.wn-pole { background: #11181C; border: 1px solid #36434A; border-radius: 5px; padding: 5px; display: flex;
  flex-direction: column; gap: 4px; }
.wn-lamp { width: 30px; height: 15px; border-radius: 3px; background: #2B363C; }
.wn-andon .name { color: #DCE3E7; font-size: 0.86rem; margin-top: 0.45rem; }
.wn-andon .num { font-family: 'Barlow Condensed', Arial, sans-serif; font-size: 1.35rem; color: #FFFFFF; line-height: 1.1; }

.wn-head { border-bottom: 1px solid #D5DCE0; margin: 0.2rem 0 1rem 0; padding-bottom: 0.5rem; }
.wn-head h2 { margin: 0 !important; padding: 0 !important; font-size: 1.85rem !important; }
.wn-head p { margin: 0.15rem 0 0 0; color: #5D6B75; }

.wn-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 0.75rem; margin-bottom: 1rem; }
.wn-tile { background: #FFFFFF; border: 1px solid #D5DCE0; border-left: 4px solid #A9B6BE; border-radius: 0; padding: 0.7rem 0.9rem; }
.wn-tile .t { color: #5D6B75; font-size: 0.86rem; }
.wn-tile .v { font-family: 'Barlow Condensed', Arial, sans-serif; font-size: 1.85rem; font-weight: 600; color: #1C2429; line-height: 1.15; }
.wn-tile .n { color: #5D6B75; font-size: 0.82rem; }

.wn-row { background: #FFFFFF; border: 1px solid #D5DCE0; border-radius: 4px; padding: 0.65rem 0.9rem; margin-bottom: 0.5rem;
  display: grid; grid-template-columns: 14px 1.4fr 1.6fr 0.9fr 1.3fr; gap: 0.9rem; align-items: center; font-size: 0.92rem; }
.wn-dot { width: 11px; height: 11px; border-radius: 50%; }
.wn-row .title { font-weight: 600; color: #1C2429; }
.wn-row .muted { color: #5D6B75; }
.wn-chain { background: #FFFFFF; border: 1px solid #D5DCE0; border-radius: 4px; padding: 0.9rem 1rem; margin-bottom: 0.7rem; }
.wn-chain .steps { color: #1C2429; font-size: 0.95rem; }
.wn-chain .money { color: #5D6B75; font-size: 0.88rem; margin-top: 0.35rem; }
.wn-answer { background: #FFFFFF; border: 1px solid #D5DCE0; border-left: 4px solid #2F5D7C; border-radius: 0; padding: 1rem 1.2rem; }
.wn-answer .headline { font-family: 'Barlow Condensed', Arial, sans-serif; font-size: 1.5rem; font-weight: 600; color: #1C2429; }
.wn-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 0.75rem; margin-bottom: 1rem; }
.wn-div { background: #FFFFFF; border: 1px solid #D5DCE0; border-radius: 4px; padding: 0.75rem 0.9rem; }
.wn-div .h { font-family: 'Barlow Condensed', Arial, sans-serif; font-size: 1.2rem; font-weight: 600; color: #1C2429;
  display: flex; justify-content: space-between; margin-bottom: 0.35rem; }
.wn-dept { display: grid; grid-template-columns: 12px 1fr auto; gap: 0.55rem; align-items: center; padding: 0.22rem 0;
  border-top: 1px solid #EEF1F2; font-size: 0.92rem; color: #1C2429; }
.wn-dept .s { font-family: 'Barlow Condensed', Arial, sans-serif; font-size: 1.05rem; }
@media (max-width: 900px) { .wn-row { grid-template-columns: 14px 1fr; } .wn-score { border-right: none; } }
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(text) -> str:
    return html.escape(str(text))


def hero(score: float, light: str, change: float, areas: dict, labels: dict) -> None:
    """The dark header band: overall score + one andon signal tower per area."""
    towers = []
    for key, area in areas.items():
        lamps = "".join(f'<div class="wn-lamp" style="background:{COLOURS[c] if area["light"] == c else "#2B363C"}"></div>'
                        for c in ("red", "amber", "green"))
        towers.append(f'<div class="wn-andon" title="{esc(area["detail"])}"><div class="wn-pole">{lamps}</div>'
                      f'<div class="name">{esc(labels[key])}</div><div class="num">{area["score"]:.0f}</div></div>')
    st.markdown(f'''<div class="wn-hero">
      <div class="wn-score"><div class="label">Company health, end of October</div>
        <div class="value" style="color:{COLOURS[light]}">{score:.0f}</div>
        <div class="delta">{change:+.1f} points since week 1, out of 100</div></div>
      <div class="wn-andons">{"".join(towers)}</div></div>''', unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "") -> None:
    from tower.i18n import t          # German titles when the user chose Deutsch (subtitles stay English unless translated)
    st.markdown(f'<div class="wn-head"><h2>{esc(t(title))}</h2><p>{esc(t(subtitle))}</p></div>', unsafe_allow_html=True)


def tiles(items: list[tuple]) -> None:
    """items = [(label, value, note, light or None), ...]"""
    cells = []
    for label, value, note, light in items:
        colour = COLOURS.get(light, "#A9B6BE")
        cells.append(f'<div class="wn-tile" style="border-left-color:{colour}"><div class="t">{esc(label)}</div>'
                     f'<div class="v">{esc(value)}</div><div class="n">{esc(note)}</div></div>')
    st.markdown(f'<div class="wn-tiles">{"".join(cells)}</div>', unsafe_allow_html=True)


def warning_rows(warnings: list[dict]) -> None:
    colour = {"high": COLOURS["red"], "medium": COLOURS["amber"], "low": "#A9B6BE"}
    rows = [f'<div class="wn-row"><div class="wn-dot" style="background:{colour[w["severity"]]}"></div>'
            f'<div class="title">{esc(w["title"])}</div><div class="muted">{esc(w["evidence"])}</div>'
            f'<div class="muted">First signal: {esc(w["first_signal"])}</div>'
            f'<div>{esc(w["action"])} <span class="muted">({esc(w["owner"])})</span></div></div>' for w in warnings]
    st.markdown("".join(rows), unsafe_allow_html=True)


def chain_card(report: dict, kind_labels: dict) -> None:
    steps = " → ".join(esc(e["title"]) for e in report["events"])
    money = "; ".join(f"{esc(kind_labels[k])} {v:+,.0f} €" for k, v in report["impacts"].items())
    mark = "Verified by the copilots' code" if report["verified"] else "Not verified"
    st.markdown(f'<div class="wn-chain"><div class="steps">{steps}</div>'
                f'<div class="money">{mark}. {money}</div></div>', unsafe_allow_html=True)


def answer_box(answer: dict) -> None:
    st.markdown(f'<div class="wn-answer"><div class="headline">{esc(answer.get("headline", ""))}</div>'
                f'<p>{esc(answer.get("answer", ""))}</p></div>', unsafe_allow_html=True)


def department_grid(divisions: dict, areas: dict, members: dict, division_labels: dict, area_labels: dict) -> None:
    """One white panel per division, one line per department with a status lamp and the score."""
    panels = []
    for division, info in divisions.items():
        rows = "".join(f'<div class="wn-dept" title="{esc(areas[a]["detail"])}"><div class="wn-dot" style="background:'
                       f'{COLOURS[areas[a]["light"]]}"></div><div>{esc(area_labels[a])}</div>'
                       f'<div class="s">{areas[a]["score"]:.0f}</div></div>' for a in members[division])
        panels.append(f'<div class="wn-div"><div class="h"><span>{esc(division_labels[division])}</span>'
                      f'<span style="color:{COLOURS[info["light"]]}">{info["score"]:.0f}</span></div>{rows}</div>')
    st.markdown(f'<div class="wn-grid">{"".join(panels)}</div>', unsafe_allow_html=True)
