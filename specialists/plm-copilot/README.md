# 🛠️ Werk Nord Engineering and Product Lifecycle Copilot

Design changes (ECRs), product revisions and the bill of materials.

| Check | Finding |
|---|---|
| Changes stuck longer than 10 days | **ECR-302** (the L2 tool-change interval from the 8D) waits **21 days** for approval while the drift continues |
| Revision mismatch | P-E housing revision C released, production still builds **B**: 300 old housings (**54,000 EUR**) |
| Change impact | ECR-301 touches **P-E and P-G** and **3 open orders** |
| Trap | ECR-298 closed properly: no action |

`uv run pytest -q`
