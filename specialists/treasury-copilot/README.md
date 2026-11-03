# 🏦 Werk Nord Treasury Copilot

**What it does:** a **13-week cash forecast** (receipts by customer and payment behaviour; payroll, VAT, suppliers, loan, capex), a liquidity buffer, scenarios and a Monte Carlo range. Code only.

| Result | Value |
|---|---|
| First week below the 300k EUR buffer | **week 8** (payroll + VAT + the 350k EUR machine + Becker's 146k EUR blocked invoices) |
| Gap to close | **244,521 EUR** |
| Options | credit line (CFO), buy the machine 2 weeks later (plant manager), settle the Becker dispute (sales director) |
| Monte Carlo (3,000 runs, receipts +/- 12 %) | the risk of falling below the buffer starts in week 8 |

**Bug found:** due dates computed from the calendar put payroll and VAT in the wrong weeks; an explicit payment calendar (like a real treasury plan) fixed it.

`uv run pytest -q`
