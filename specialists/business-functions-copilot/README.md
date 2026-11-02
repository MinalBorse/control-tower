# 🏢 Business Functions Copilot

The sixth Werk Nord copilot: **Marketing, R&D, Quality, HR, Health & Safety, Energy, Procurement, Customer Service and IT**.

## The department framework

Every department is described **once, as data** in `enterprise/departments.py`: KPIs with target, floor and weekly values, notes, an owner and a playbook. Everything else is generic code: scores, traffic lights, warnings, tools, one agent per department, and the MCP server. **Adding a department means adding one entry, with no new code.**

| Rule | Meaning |
|---|---|
| KPI score | 100 at target, 0 at floor, straight line in between |
| Light | green ≥ 85, amber ≥ 65, red < 65 |
| Department score | average of its KPI scores |
| Warning R1 "in the red" | first week a KPI score drops below 65 |
| Warning R2 "falling" | the score fell two weeks in a row and is now below 85 |

## Least privilege per department

`make_department_tools("hr")` builds tools that can only read HR. Each department agent gets only its own tools, so the HR agent cannot read marketing numbers. The Control Tower's hierarchical review uses these agents as workers under the division leads.

## October 2026

The rules find all **23 planted KPI stories** and **stay quiet on the 7 healthy controls** (for example lost-time incidents, ERP uptime). The first version of the data had two "healthy" controls that were not healthy against their own targets; the evaluation caught it.

`uv run pytest -q` · `uv run python -m enterprise.mcp_server`
