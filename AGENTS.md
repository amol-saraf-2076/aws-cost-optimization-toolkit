# AWS cost optimization toolkit — repository guidance

This public reference toolkit compares two seven-day windows of AWS Cost Explorer spend and prepares a read-only review queue. Start with README.md and the scoped skill for the task. Existing Copilot instructions are authoritative alongside this file.

## Task routing

| Task | Read first |
|---|---|
| Spend calculations, credits, thresholds, CSV review | .github/skills/finops/SKILL.md, optimize.py, test_optimize.py |
| Cost Explorer collection, Lambda, IAM | .github/skills/aws-cloudops/SKILL.md, optimize.py, README.md |
| Regressions, CI and reproducibility | .github/skills/devops-testing/SKILL.md, test_optimize.py, docs/testing/LOCAL-VALIDATION.md |

Keep diffs small. Read only necessary files and expand when tests or imports require it. Do not call live AWS, deploy, or use real billing records for routine tests. Never include credentials or employer/client information. Preserve existing functionality, document assumptions and report actual validation results. Changes to public releases or live service access require maintainer review.
