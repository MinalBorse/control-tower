# ⚖️ Werk Nord Legal and Contracts Copilot

Every contract with its deadlines and risky clauses; code checks, a lawyer approves every flag.

| Check | October result |
|---|---|
| Auto-renewal notice deadlines (and deadlines just missed) | **Nordlog**: cancel by 15 Nov (12 days) or it renews for 2 years |
| Unlimited liability | **Kontakt GmbH** supply contract |
| Penalty without a maximum | **Becker** |
| Expired NDA still in use | **Formosa Microparts**: drawings shared after the NDA expired |
| Traps (correctly not flagged) | Elbe Steel ends without auto-renewal (successor signed); Atlanta under US law, already reviewed |

**Bug found:** the planted Nordlog deadline had already passed; the copilot now also reports deadlines missed in the last 30 days ("it has renewed"). `uv run pytest -q`
