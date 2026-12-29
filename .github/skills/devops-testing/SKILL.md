---
name: devops-testing
description: "Run deterministic offline regression tests and assess CI evidence without invoking AWS."
---

# Development testing

Reproduce the problem with a minimal fixture and add a failing regression before changing behavior. Run the unit tests and compare synthetic output to EXAMPLE.md, then verify the CSV header and a known decision. Use docs/testing/LOCAL-VALIDATION.md for commands. Keep existing Python compatibility and review actual CI state; an action requiring approval is not a pass. Prefer standard-library changes. If a test fails, retain the failure evidence and do not weaken checks simply to pass.
