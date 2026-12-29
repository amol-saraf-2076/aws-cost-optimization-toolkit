---
name: aws-cloudops
description: "Review the read-only AWS Cost Explorer collection and Lambda boundary using mocked requests."
---

# AWS CloudOps review

Inspect collect, analyze and lambda_handler in optimize.py. Confirm UTC start and exclusive end, daily granularity, UnblendedCost, SERVICE grouping, pagination termination, estimated flags and unit validation. Use unittest mocks to test request contracts and malformed provider responses. Do not run live calls, install credentials, provision resources or expand permissions. Any IAM example must be read-only and document its scope, with only the log permissions required by the Lambda deployment. Do not log billing payloads or secrets.
