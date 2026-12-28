"""Read-only AWS spend analysis. A recommendation always requires human review."""
import argparse
import csv
import json
import logging
import os
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

D = Decimal
logger = logging.getLogger(__name__)
CHECKS = {
    "EC2": "Compare running hours and CPU with memory and peak load before resizing.",
    "RDS": "Check instance hours, storage growth and read replica utilization.",
    "S3": "Compare storage classes, retrieval charges and object age.",
    "VPC": "Inspect NAT bytes, endpoint coverage and cross-zone transfer."
}


class CostAnalysisError(RuntimeError):
    """Sanitized error raised when cost analysis cannot be completed."""


def _parse_cost(raw):
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Invalid UnblendedCost amount")
    try:
        amount = D(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Invalid UnblendedCost amount") from None
    if not amount.is_finite():
        raise ValueError("Invalid UnblendedCost amount")
    return amount


def _mapping(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"Invalid Cost Explorer response: {field}")
    return value


def compare(days, end, threshold=D("10")):
    expected = {end - timedelta(days=i) for i in range(1, 15)}
    if set(days) != expected or not threshold.is_finite() or threshold < 0:
        raise ValueError("Need 14 consecutive UTC dates and a non-negative threshold")
    totals = defaultdict(lambda: [D(0), D(0)])
    for day, charges in days.items():
        for service, raw in charges.items():
            amount = _parse_cost(raw)
            totals[service][int(day >= end - timedelta(days=7))] += amount
    rows = []
    for service, (old, new) in sorted(totals.items()):
        delta = new - old
        status = ("new" if old == 0 and new > 0 else
                  "review" if delta > 0 and delta >= threshold else
                  "decreased" if delta < 0 else "monitor")
        check = next((v for k, v in CHECKS.items() if k in service.upper()),
                     "Check service usage, region, discounts and credits.")
        rows.append(dict(service=service, previous_usd=f"{old:.2f}", current_usd=f"{new:.2f}",
                         delta_usd=f"{delta:.2f}", change_pct=f"{delta*100/old:.1f}" if old > 0 else None,
                         status=status, next_check=check if status in ("new", "review") else ""))
    return sorted(rows, key=lambda r: D(r["delta_usd"]), reverse=True)


def collect(client, end):
    start = end - timedelta(days=14)
    request = dict(TimePeriod={"Start": str(start), "End": str(end)},
                   Granularity="DAILY", Metrics=["UnblendedCost"],
                   GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}])
    days, estimated, tokens = {}, set(), set()
    while True:
        try:
            page = client.get_cost_and_usage(**request)
        except Exception as exc:
            logger.error("cost_explorer_request_failed",
                         extra={"error_type": type(exc).__name__})
            raise CostAnalysisError("Cost Explorer request failed") from None
        page = _mapping(page, "page")
        results = page.get("ResultsByTime")
        if not isinstance(results, list):
            raise ValueError("Invalid Cost Explorer response: ResultsByTime")
        for item in results:
            item = _mapping(item, "result")
            period = _mapping(item.get("TimePeriod"), "TimePeriod")
            raw_day = period.get("Start")
            if not isinstance(raw_day, str):
                raise ValueError("Invalid Cost Explorer response: TimePeriod.Start")
            try:
                day = date.fromisoformat(raw_day)
            except ValueError:
                raise ValueError("Invalid Cost Explorer response: TimePeriod.Start") from None
            if day.isoformat() != raw_day or not start <= day < end:
                raise ValueError("Invalid Cost Explorer response: date outside requested range")
            if "Estimated" in item and not isinstance(item["Estimated"], bool):
                raise ValueError("Invalid Cost Explorer response: Estimated")
            bucket = days.setdefault(day, defaultdict(Decimal))
            if item.get("Estimated"):
                estimated.add(str(day))
            groups = item.get("Groups")
            if not isinstance(groups, list):
                raise ValueError("Invalid Cost Explorer response: Groups")
            for group in groups:
                group = _mapping(group, "group")
                keys = group.get("Keys")
                if (not isinstance(keys, list) or len(keys) != 1 or
                        not isinstance(keys[0], str) or not keys[0]):
                    raise ValueError("Invalid Cost Explorer response: Keys")
                metrics = _mapping(group.get("Metrics"), "Metrics")
                cost = _mapping(metrics.get("UnblendedCost"), "UnblendedCost")
                if cost.get("Unit") != "USD":
                    raise ValueError("Only USD is supported")
                if "Amount" not in cost:
                    raise ValueError("Invalid Cost Explorer response: UnblendedCost.Amount")
                bucket[keys[0]] += _parse_cost(cost["Amount"])
        token = page.get("NextPageToken")
        if token is None:
            return days, sorted(estimated)
        if not isinstance(token, str) or not token:
            raise ValueError("Invalid Cost Explorer response: NextPageToken")
        if token in tokens:
            raise ValueError("Repeated page token")
        tokens.add(token)
        request["NextPageToken"] = token


def analyze(client, end, threshold=D(10)):
    days, estimates = collect(client, end)
    return {"start": str(end-timedelta(days=14)), "end_exclusive": str(end),
            "estimated_days": estimates, "services": compare(days, end, threshold)}


def lambda_handler(event, context):
    try:
        threshold = D(os.environ.get("FINOPS_THRESHOLD", "10"))
        if not threshold.is_finite() or threshold < 0:
            raise ValueError("Invalid threshold")
        import boto3
        return analyze(boto3.client("ce", region_name="us-east-1"),
                       datetime.now(timezone.utc).date(), threshold)
    except Exception as exc:
        logger.error("cost_analysis_failed", extra={"error_type": type(exc).__name__})
        raise CostAnalysisError("Cost analysis failed") from None


def csv_report(rows, path):
    with open(path, "w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["service", "previous_usd", "current_usd",
                                                   "delta_usd", "change_pct", "status", "next_check"])
        writer.writeheader()
        for row in rows:
            name = row["service"]
            if name.lstrip().startswith(("=", "+", "-", "@")):
                name = "'" + name
            writer.writerow(dict(row, service=name))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true")
    p.add_argument("--csv")
    p.add_argument("--threshold", type=D, default=D(10))
    args = p.parse_args()
    if args.live:
        import boto3
        result = analyze(boto3.client("ce", region_name="us-east-1"),
                         datetime.now(timezone.utc).date(), args.threshold)
    else:
        data = json.loads(Path(__file__).with_name("sample.json").read_text())
        days = {date.fromisoformat(k): v for k, v in data.items()}
        result = {"source": "synthetic", "services": compare(days, max(days)+timedelta(days=1), args.threshold)}
    if args.csv:
        csv_report(result["services"], args.csv)
    print(json.dumps(result, indent=2))
