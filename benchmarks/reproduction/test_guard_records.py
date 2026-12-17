"""Independently check the ownership study records without downloading the PDFs."""

import json
import unittest
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
LOCK = BASE / "structure" / "ownership-lock.json"
RESULTS = BASE / "results" / "ownership"


def read(path):
    return json.loads(path.read_bytes())


class TestGuardRecords(unittest.TestCase):
    def test_ownership_lock(self):
        for name, expected in read(LOCK)["files"].items():
            path = LOCK.parent / name
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), expected)

    def check_group(self, rows, stats):
        self.assertEqual(len(rows), stats["centers"])
        for arm in ("source", "padded"):
            for method, report in stats[arm].items():
                codes = [row[arm][method] for row in rows]
                self.assertTrue(all(len(v) == 7 and set(v) <= set("saf") for v in codes))
                correct = sum(v[i] == "s" for v in codes for i in (0, 3, 5))
                incorrect = sum(v[i] == "s" for v in codes for i in (1, 2, 4, 6))
                self.assertEqual((correct, incorrect), (report["correct"], report["incorrect"]))

    def check_cohort(self, cohort):
        folder = RESULTS / cohort
        records = list(map(json.loads, (folder / "claims.jsonl").read_bytes().splitlines()))
        summary = read(folder / "summary.json")
        self.assertEqual(summary["lock_sha256"], sha256(LOCK.read_bytes()).hexdigest())
        inventory = "eu-eligibility.json" if cohort == "eu" else "eligibility.json"
        entries = read(LOCK.parent / inventory)["regions"]
        self.assertEqual(len({r["center"] for r in records}), len(records))
        actual = Counter(row["table"] for row in records)
        self.assertEqual(
            actual, {k: v["eligible"] for k, v in entries.items() if v.get("eligible")}
        )
        for row in records:
            for arm in ("source", "padded"):
                original = row[arm]["original"]
                for guard in ("geometry", "foreground", "exclusive", "connected"):
                    pairs = zip(original, row[arm][guard], strict=True)
                    self.assertTrue(all(a == b or (a, b) == ("s", "a") for a, b in pairs))
        self.check_group(records, summary)
        for name, depth in (("tables", 2), ("excerpts", 1)):
            groups = defaultdict(list)
            for row in records:
                groups["/".join(row["table"].split("/")[:depth])].append(row)
            reported = read(folder / f"{name}.json")
            self.assertEqual(groups.keys(), reported.keys())
            for key, rows in groups.items():
                self.check_group(rows, reported[key])
        return summary

    def test_us_development(self):
        self.assertNotIn("decision", self.check_cohort("us"))

    def test_eu_minimum_evidence(self):
        summary = self.check_cohort("eu")
        initial = summary["padded"]["original"]
        after = summary["padded"]["connected"]
        self.assertLess(initial["incorrect"], 30)
        self.assertEqual(summary["decision"], "unevaluable")
        self.assertEqual((initial["incorrect"], after["incorrect"]), (14, 0))
        self.assertEqual((initial["correct"], after["correct"]), (477, 468))
