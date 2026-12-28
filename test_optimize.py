import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from optimize import CostAnalysisError, collect, compare, csv_report, lambda_handler


class Costs(TestCase):
    def setUp(self):
        self.end = date(2026, 9, 15)
        self.days = {self.end - timedelta(days=i): {"EC2": "1.01"} for i in range(1, 15)}

    def test_boundary_and_zero_baseline(self):
        self.days[date(2026, 9, 8)] = {"VPC": "2.01"}
        new, old = compare(self.days, self.end)
        self.assertEqual((new["status"], new["change_pct"]), ("new", None))
        self.assertEqual(old["delta_usd"], "-1.01")

    def test_threshold_boundaries(self):
        for delta, expected in (("9.99", "monitor"), ("10.00", "review"), ("10.01", "review")):
            with self.subTest(delta=delta):
                days = {self.end - timedelta(days=i): {"EC2": "1.00"} for i in range(1, 15)}
                days[self.end - timedelta(days=1)]["EC2"] = str(Decimal("1.00") + Decimal(delta))
                self.assertEqual(compare(days, self.end)[0]["status"], expected)

    def test_missing_day(self):
        self.days.popitem()
        with self.assertRaises(ValueError):
            compare(self.days, self.end)

    def test_negative_credit(self):
        self.days[date(2026, 9, 1)]["credit"] = "-1.00"
        self.assertIsNone(compare(self.days, self.end)[0]["change_pct"])

    def test_negative_baseline_has_no_percentage(self):
        for day in self.days:
            self.days[day]["EC2"] = ("-1.00" if day < self.end - timedelta(days=7) else "1.00")
        row = compare(self.days, self.end)[0]
        self.assertEqual(row["status"], "review")
        self.assertIsNone(row["change_pct"])

    def test_pagination_merges_results_and_flags_estimates(self):
        day = {
            "TimePeriod": {"Start": "2026-09-01"},
            "Estimated": True,
            "Groups": [{
                "Keys": ["EC2"],
                "Metrics": {"UnblendedCost": {"Unit": "USD", "Amount": "1.50"}},
            }],
        }
        client = Mock()
        client.get_cost_and_usage.side_effect = [
            {"ResultsByTime": [day], "NextPageToken": "abc"},
            {"ResultsByTime": [day]},
        ]
        days, estimates = collect(client, self.end)
        self.assertEqual(days[date(2026, 9, 1)]["EC2"], 3)
        self.assertEqual(estimates, ["2026-09-01"])
        self.assertEqual(client.get_cost_and_usage.call_args.kwargs["NextPageToken"], "abc")

    def test_malformed_cost_amounts_rejected_consistently(self):
        for amount in ("bad", "NaN", "Infinity", "-Infinity", "", None, True):
            with self.subTest(amount=repr(amount)):
                cost = {"Unit": "USD", "Amount": amount}
                with self.assertRaisesRegex(ValueError, "Invalid UnblendedCost amount"):
                    collect(self.cost_client(cost), self.end)
                with self.assertRaisesRegex(ValueError, "Invalid UnblendedCost amount"):
                    compare(self.days_with_amount(amount), self.end)

    def test_malformed_cost_explorer_responses_rejected(self):
        cases = (
            ("invalid", "ResultsByTime"),
            ([{"TimePeriod": {}, "Groups": []}], "TimePeriod.Start"),
            ([{"TimePeriod": {"Start": "not-a-date"}, "Groups": []}], "TimePeriod.Start"),
            ([{"TimePeriod": {"Start": "2026-09-15"}, "Groups": []}], "date outside"),
            ([{"TimePeriod": {"Start": "2026-09-01"}, "Estimated": "yes", "Groups": []}], "Estimated"),
            ([{"TimePeriod": {"Start": "2026-09-01"}, "Groups": {}}], "Groups"),
            ([{"TimePeriod": {"Start": "2026-09-01"}, "Groups": [{"Keys": [], "Metrics": {}}]}], "Keys"),
            ([{"TimePeriod": {"Start": "2026-09-01"}, "Groups": [{"Keys": ["EC2"], "Metrics": {}}]}], "UnblendedCost"),
            ([{"TimePeriod": {"Start": "2026-09-01"}, "Groups": [{"Keys": ["EC2"], "Metrics": {"UnblendedCost": {"Unit": "USD"}}}]}], "Amount"),
            ([{"TimePeriod": {"Start": "2026-09-01"}, "Groups": [{"Keys": ["EC2"], "Metrics": {"UnblendedCost": {"Unit": "EUR", "Amount": "1.00"}}}]}], "Only USD"),
        )
        for results, message in cases:
            with self.subTest(message=message):
                client = Mock()
                client.get_cost_and_usage.return_value = {"ResultsByTime": results}
                with self.assertRaisesRegex(ValueError, message):
                    collect(client, self.end)

    def test_repeated_pagination_token_rejected(self):
        client = Mock()
        client.get_cost_and_usage.side_effect = [
            {"ResultsByTime": [], "NextPageToken": "repeat"},
            {"ResultsByTime": [], "NextPageToken": "repeat"},
        ]
        with self.assertRaisesRegex(ValueError, "Repeated page token"):
            collect(client, self.end)

    def test_malformed_pagination_token_rejected(self):
        for token in ("", 0, []):
            with self.subTest(token=repr(token)):
                client = Mock()
                client.get_cost_and_usage.return_value = {
                    "ResultsByTime": [], "NextPageToken": token,
                }
                with self.assertRaisesRegex(ValueError, "NextPageToken"):
                    collect(client, self.end)

    def test_lambda_threshold_is_configurable_and_defaults_to_ten(self):
        client = self.lambda_client()
        boto3 = Mock()
        boto3.client.return_value = client
        with patch.dict("sys.modules", {"boto3": boto3}):
            with patch.dict(os.environ, {}, clear=True):
                default_result = lambda_handler({}, None)
            with patch.dict(os.environ, {"FINOPS_THRESHOLD": "20"}):
                configured_result = lambda_handler({}, None)
        self.assertEqual(default_result["services"][0]["status"], "review")
        self.assertEqual(configured_result["services"][0]["status"], "monitor")
        self.assertEqual(boto3.client.call_args.kwargs, {"region_name": "us-east-1"})

    def test_lambda_rejects_invalid_threshold_without_client_call(self):
        boto3 = Mock()
        with patch.dict("sys.modules", {"boto3": boto3}):
            with patch.dict(os.environ, {"FINOPS_THRESHOLD": "NaN"}):
                with self.assertLogs("optimize", level="ERROR"):
                    with self.assertRaisesRegex(CostAnalysisError, "Cost analysis failed"):
                        lambda_handler({}, None)
        boto3.client.assert_not_called()

    def test_lambda_errors_are_sanitized_and_logged(self):
        client = Mock()
        client.get_cost_and_usage.side_effect = RuntimeError("synthetic sensitive detail")
        boto3 = Mock()
        boto3.client.return_value = client
        with patch.dict("sys.modules", {"boto3": boto3}):
            with self.assertLogs("optimize", level="ERROR") as captured:
                with self.assertRaisesRegex(CostAnalysisError, "Cost analysis failed"):
                    lambda_handler({}, None)
        self.assertNotIn("synthetic sensitive detail", "\n".join(captured.output))

    def test_csv(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "out.csv"
            csv_report([{"service": "=A1"}], path)
            self.assertIn("'=A1", path.read_text())

    def test_synthetic_fixture_matches_documented_output(self):
        root = Path(__file__).parent
        output = subprocess.run(
            [sys.executable, "optimize.py"], cwd=root, check=True, capture_output=True, text=True
        ).stdout
        self.assertEqual(output, (root / "EXAMPLE.md").read_text())

    def cost_client(self, cost):
        client = Mock()
        client.get_cost_and_usage.return_value = {
            "ResultsByTime": [{
                "TimePeriod": {"Start": "2026-09-01"},
                "Groups": [{"Keys": ["EC2"], "Metrics": {"UnblendedCost": cost}}],
            }],
        }
        return client

    def days_with_amount(self, amount):
        return {day: {"EC2": amount} for day in self.days}

    def lambda_client(self):
        end = datetime.now(timezone.utc).date()
        results = []
        for i in range(14, 0, -1):
            day = end - timedelta(days=i)
            amount = "3.00" if day >= end - timedelta(days=7) else "1.00"
            results.append({
                "TimePeriod": {"Start": str(day)},
                "Groups": [{
                    "Keys": ["EC2"],
                    "Metrics": {"UnblendedCost": {"Unit": "USD", "Amount": amount}},
                }],
            })
        client = Mock()
        client.get_cost_and_usage.return_value = {"ResultsByTime": results}
        return client
