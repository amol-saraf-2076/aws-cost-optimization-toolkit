# Project map

The toolkit is deliberately small. No database or cloud deployment is needed for synthetic development.

- optimize.py: collect Cost Explorer pages (live only with explicit authorization), compare weekly Decimal totals, create read-only review recommendations, export CSV, expose Lambda handler.
- sample.json and EXAMPLE.md: reproducible synthetic fixture and expected CLI output.
- test_optimize.py: unit tests and mocked collection checks.
- .github/workflows/verify.yml and .gitlab-ci.yml: hosted verification definitions.
- README.md: supported use, scope and operational constraints.

Review data sensitivity, billing semantics and permissions at every live integration boundary. The toolkit reports spend changes, not guaranteed optimization outcomes.
