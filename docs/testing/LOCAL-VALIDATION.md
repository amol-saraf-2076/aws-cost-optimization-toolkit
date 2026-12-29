# Local validation

Run from the repository root using Python 3.11 or 3.13 where available (the configured CI matrix). The local synthetic path uses only the standard library.

```sh
python3 -m unittest -v
python3 optimize.py | diff -u EXAMPLE.md -
python3 optimize.py --threshold 10 --csv /tmp/finops-review.csv
```

No credentials or cloud API requests are needed. Inspect the CSV header and the synthetic EC2 review and VPC new-charge rows. For a collector change use mocks covering pagination, estimated flags, malformed amounts and non-USD data as appropriate. Record Python version, commands, results and any failing or unavailable checks. Do not run --live without separate maintainer authorization.
