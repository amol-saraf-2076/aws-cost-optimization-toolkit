from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import Mock
from pathlib import Path
from tempfile import TemporaryDirectory

from optimize import compare, collect, csv_report


class Costs(TestCase):
    def setUp(self):
        self.end = date(2026, 9, 15)
        self.days = {self.end - timedelta(days=i): {"EC2": "1.01"} for i in range(1, 15)}

    def test_boundary_and_zero_baseline(self):
        self.days[date(2026, 9, 8)] = {"VPC": "2.01"}
        new, old = compare(self.days, self.end)
        self.assertEqual((new["status"], new["change_pct"]), ("new", None))
        self.assertEqual(old["delta_usd"], "-1.01")

    def test_threshold(self):
        self.days[date(2026, 9, 14)]["EC2"] = "11.01"
        self.assertEqual(compare(self.days, self.end)[0]["status"], "review")

    def test_missing_day(self):
        self.days.popitem()
        with self.assertRaises(ValueError):
            compare(self.days, self.end)

    def test_negative_credit(self):
        self.days[date(2026, 9, 1)]["credit"] = "-1.00"
        self.assertIsNone(compare(self.days, self.end)[0]["change_pct"])

    def test_pagination(self):
        day = {"TimePeriod":{"Start":"2026-09-01"}, "Estimated": True,
               "Groups":[{"Keys":["EC2"], "Metrics":{"UnblendedCost":{"Unit":"USD","Amount":"1.50"}}}]}
        ce = Mock()
        ce.get_cost_and_usage.side_effect = [{"ResultsByTime":[day],"NextPageToken":"abc"},
                                             {"ResultsByTime":[day]}]
        days, estimates = collect(ce, self.end)
        self.assertEqual(days[date(2026, 9, 1)]["EC2"], 3)
        self.assertEqual(estimates, ["2026-09-01"])
        self.assertEqual(ce.get_cost_and_usage.call_args.kwargs["NextPageToken"], "abc")

    def test_csv(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"out.csv"
            csv_report([{"service":"=A1"}], path)
            self.assertIn("'=A1", path.read_text())
