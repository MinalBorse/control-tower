# 🧾 Werk Nord Tax Copilot

VAT treatment of every invoice and the filing deadlines. **Simplified** German/EU rules for the demo; real tax questions need a tax adviser.

| Rule | Finding |
|---|---|
| EU business customer: 0 % with reverse charge and VAT ID | **Vogel (AT)** charged 19 % German VAT; **Dupont (FR)** without a VAT ID |
| Export: 0 % with a proof of export | **Atlanta Tools (US)** without the proof (the customs hold) |
| Monthly VAT return by the 10th | October return due in **7 days**, not filed |
| Traps | Zurich export with proof, and Hartmann at 19 %: both correct |

`uv run pytest -q`
