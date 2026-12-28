# AWS cost optimization toolkit

Find the services behind a weekly AWS bill change, separate new charges from growth, and export a review queue for a FinOps meeting.

[Example report](EXAMPLE.md) · [GitHub Actions](https://github.com/amol-saraf-2076/aws-cost-optimization-toolkit/actions) · [GitLab CI](https://gitlab.com/amol-saraf-2076/aws-cost-optimization-toolkit/-/pipelines)

## Run locally

```sh
python3 optimize.py --threshold 10 --csv review.csv
python3 -m unittest -v
```

The synthetic fixture compares September 1–7 with September 8–14. This example uses no credentials.

| Service | First week | Second week | Decision |
| --- | ---: | ---: | --- |
| EC2 | $87.50 | $136.50 | Review the $49 increase against running hours and utilization. |
| VPC | $0 | $10.50 | Investigate new network usage. |
| RDS | $52.50 | $42.00 | Check whether the decrease is expected. |
| S3 | $14.70 | $14.70 | Monitor. |

## Collect real AWS spend

```sh
python3 -m pip install -r requirements.txt
python3 optimize.py --live --threshold 25 --csv review.csv
```

The live path requires Cost Explorer and ce:GetCostAndUsage. API requests may incur charges. The collector reads 14 UTC days ending at today's start, merges pages and flags estimated dates. It rejects missing dates and non-USD results. The threshold applies to weekly increases in unblended USD cost. A positive new charge is always flagged. Zero and negative baselines have no percentage change.

## Lambda and budget integration

For scheduled use, package optimize.py and its dependencies for Python 3.13. Use `optimize.lambda_handler` with a read-only execution role. Configure the optional `FINOPS_THRESHOLD` Lambda environment variable as a non-negative USD amount; it defaults to `10`, matching the command-line and `analyze()` defaults. Invalid settings or failed analysis raise a sanitized `CostAnalysisError`. Structured error logs include an event name and exception type only, not API response or billing data. A Step Functions task can consume the returned JSON. Protect the report as billing data. The function makes no infrastructure changes.

The example [read-only IAM policy](examples/cost-explorer-readonly-policy.json) grants `ce:GetCostAndUsage` and narrowly scoped CloudWatch Logs permissions. Cost Explorer does not support resource-level authorization for this action, so its `Resource: "*"` is required. Replace `<function-name>` with the deployed function's log group name and review the policy against your account's logging setup before use.

CI runs the unittest suite against synthetic and mocked data and checks that `optimize.py` output matches `EXAMPLE.md`. GitHub Actions are pinned to verified commit SHAs. Tests and fixture checks do not call AWS.

Pair the analysis with the [published monthly AWS Budgets module](https://registry.terraform.io/modules/amol-saraf-2076/cloudops-toolkit/aws/latest). Check utilization, service objectives and commitment coverage before recommending any change. Reported increases are not projected savings.

[MIT license](LICENSE) · [Amol Saraf](https://github.com/amol-saraf-2076)
