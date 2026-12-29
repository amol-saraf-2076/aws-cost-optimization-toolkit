---
name: finops
description: "Review weekly AWS spend comparisons, Decimal amounts, thresholds, credits and safe CSV output."
---

# FinOps review

Read the relevant calculate/format paths in optimize.py and their tests. Preserve 14 consecutive UTC days, two complete seven-day periods, USD semantics and Decimal arithmetic. Treat zero or negative baseline percentages distinctly; new positive charges and exact threshold boundaries need explicit tests. Separate detected cost increases from potential savings. Preserve spreadsheet-safe service fields. Use synthetic sample.json or small constructed fixtures; never run live Cost Explorer during review. Confirm CSV and example report parity.
