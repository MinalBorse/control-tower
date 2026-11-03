# ⚡ Werk Nord Energy Optimisation Copilot

Moves **flexible** electricity loads to cheaper hours with an exact search over every allowed start hour; production is never moved.

| | Today | Optimised |
|---|---|---|
| Heat-treatment furnace | 17:00 (evening peak) | 00:00 |
| Compressed-air storage | 08:00 | 02:00 |
| Forklift and EV charging | 18:00 | 22:00 |
| Demand peak | 1,950 kW | **1,200 kW** |
| Cost per month | 150,312 EUR | 132,560 EUR (**−17,752 EUR, −11.8 %**) |

Prices and the demand charge (120 EUR per kW and year) are assumptions; use your own grid tariff.
**Bug found:** the first version used 120 EUR per kW and **month** and claimed 76k EUR a month. `uv run pytest -q`
