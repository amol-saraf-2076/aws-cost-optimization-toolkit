"""Read-only AWS spend analysis. A recommendation always requires human review."""
import argparse
import csv
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

D = Decimal
CHECKS = {
    "EC2": "Compare running hours and CPU with memory and peak load before resizing.",
    "RDS": "Check instance hours, storage growth and read replica utilization.",
    "S3": "Compare storage classes, retrieval charges and object age.",
    "VPC": "Inspect NAT bytes, endpoint coverage and cross-zone transfer."
}


def compare(days, end, threshold=D("10")):
    expected = {end - timedelta(days=i) for i in range(1, 15)}
    if set(days) != expected or not threshold.is_finite() or threshold < 0:
        raise ValueError("Need 14 consecutive UTC dates and a non-negative threshold")
    totals = defaultdict(lambda: [D(0), D(0)])
    for day, charges in days.items():
        for service, raw in charges.items():
            amount = D(str(raw))
            if not amount.is_finite():
                raise ValueError("Non-finite amount")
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
    request = dict(TimePeriod={"Start": str(end-timedelta(days=14)), "End": str(end)},
                   Granularity="DAILY", Metrics=["UnblendedCost"],
                   GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}])
    days, estimated, tokens = {}, set(), set()
    while True:
        page = client.get_cost_and_usage(**request)
        for item in page["ResultsByTime"]:
            day = date.fromisoformat(item["TimePeriod"]["Start"])
            bucket = days.setdefault(day, defaultdict(Decimal))
            if item.get("Estimated"):
                estimated.add(str(day))
            for group in item["Groups"]:
                cost = group["Metrics"]["UnblendedCost"]
                if cost["Unit"] != "USD":
                    raise ValueError("Only USD is supported")
                bucket[group["Keys"][0]] += D(cost["Amount"])
        token = page.get("NextPageToken")
        if not token:
            return days, sorted(estimated)
        if token in tokens:
            raise ValueError("Repeated page token")
        tokens.add(token)
        request["NextPageToken"] = token


def analyze(client, end, threshold=D(10)):
    days, estimates = collect(client, end)
    return {"start": str(end-timedelta(days=14)), "end_exclusive": str(end),
            "estimated_days": estimates, "services": compare(days, end, threshold)}


def lambda_handler(event, context):
    import boto3
    return analyze(boto3.client("ce", region_name="us-east-1"), datetime.now(timezone.utc).date())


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
