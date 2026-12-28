# Repository guidance for GitHub Copilot

- Inspect README, relevant source and tests before proposing changes. State assumptions and keep diffs narrowly scoped.
- Prefer existing patterns and standard-library utilities; explain any proposed new dependency.
- Use synthetic or redacted data. Never include credentials, access tokens, customer data, or employer infrastructure details.
- Default to offline, local validation. Never create AWS resources, deploy, run paid API/model calls, or change account settings without explicit maintainer approval.
- Add regression tests for changed behavior, run applicable checks, and report commands and actual results. Do not claim checks passed if they were not run.
- For pull request review, prioritize security, correctness, cost impact, backwards compatibility and reproducible evidence. Explain why each significant finding matters.

## Project context
- `optimize.py` compares AWS weekly Cost Explorer figures; preserve unblended USD semantics, UTC date boundaries, pagination, estimated-date flags and CSV output.
- Default to the synthetic fixture. Never run `--live` without explicit authorization. Keep Lambda permissions read-only and treat cost data as sensitive.
- Distinguish new charges, negative or zero baselines and actual increases. Never present spending changes as guaranteed savings.
- Validate offline with `python3 -m unittest -v` and `python3 optimize.py --threshold 10 --csv /tmp/finops-review.csv`.
- A useful first improvement is to review threshold boundary and malformed billing-record behavior, add tests for any gaps and document the expected decisions.
