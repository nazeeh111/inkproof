"""Offline accounting for the registered layout results. Uses the standard library only."""

import hashlib
import json
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

BENCHMARKS = Path(__file__).resolve().parents[1]
PLAN = BENCHMARKS / "structure"
RESULTS = BENCHMARKS / "results" / "structure"


def read_json(path):
    return json.loads(path.read_bytes())


def read_rows(name):
    return [json.loads(line) for line in (RESULTS / name).read_bytes().splitlines()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = read_json(RESULTS / "summary.json")
        cls.claims = read_rows("claims.jsonl")
        cls.omissions = read_rows("omissions.jsonl")
        cls.regions = read_json(PLAN / "eligibility.json")["regions"]

    def test_frozen_population(self):
        runtime = read_json(RESULTS / "runtime.json")
        self.assertEqual(runtime["lock_sha256"], digest(PLAN / "lock.json"))
        for name, expected in read_json(PLAN / "lock.json")["files"].items():
            self.assertEqual(digest(PLAN / name), expected)
        centers = defaultdict(set)
        for row in self.claims:
            centers[row["table"]].add(row["center"])
        self.assertEqual(sum(len(ids) for ids in centers.values()), len(self.claims))
        lengths = {key: rec["eligible"] for key, rec in self.regions.items() if rec.get("eligible")}
        self.assertEqual({key: len(ids) for key, ids in centers.items()}, lengths)
        self.assertEqual(len(self.claims), 1198)
        self.assertEqual(len(self.omissions), 37)
        self.assertEqual(len({key.split("/")[0] for key in centers}), 19)
        omissions = {row["table"]: row["center"] for row in self.omissions}
        self.assertEqual(omissions, {k: min(v) for k, v in centers.items()})
        self.assertEqual(omissions, {k: self.regions[k]["omission_id"] for k in lengths})

    def check_counts(self, rows, wins, recorded):
        by_doc = defaultdict(list)
        for row, won in zip(rows, wins, strict=True):
            by_doc[row["table"].split("/")[0]].append(won)
        self.assertEqual(sum(wins), recorded["successes"])
        self.assertEqual({k: sum(v) for k, v in by_doc.items()}, recorded["per_excerpt"])
        macro = mean(mean(group) for group in by_doc.values())
        self.assertAlmostEqual(macro, recorded["excerpt_macro"], places=7)

    def test_placement(self):
        tasks = {"column_slip": (0, 1), "row_slip": (0, 2), "order_x": (3, 4), "order_y": (5, 6)}
        for condition in ("source", "padded"):
            for task, (true, false) in tasks.items():
                recorded = self.summary[condition][task]
                wins = {}
                for method in ("ink", "boxes", "simple"):
                    codes = [row[condition][method] for row in self.claims]
                    self.assertTrue(all(len(s) == 7 and set(s) <= set("saf") for s in codes))
                    successes = [s[true] + s[false] == "sf" for s in codes]
                    wins[method] = successes
                    self.check_counts(self.claims, successes, recorded[method])
                    for arm, index in [("true", true), ("false", false)]:
                        n = Counter(s[index] for s in codes)
                        counts = {"supported": n["s"], "flag": n["f"], "abstain": n["a"]}
                        self.assertEqual(counts, recorded[method][arm])
                for other in ("simple", "boxes"):
                    counts = Counter(zip(wins["ink"], wins[other], strict=True))
                    contrast = recorded["ink_vs"][other]
                    self.assertEqual(contrast["ink_only"], counts[True, False])
                    self.assertEqual(contrast["control_only"], counts[False, True])
                    self.assertEqual(contrast["both"], counts[True, True])
                    self.assertEqual(contrast["neither"], counts[False, False])
                target = 1139
                if condition == "padded":
                    target = 1 + max(sum(wins["simple"]), sum(wins["boxes"]))
                self.assertEqual(sum(wins["ink"]) >= target, recorded["target_met"])

    def test_missing_boxes(self):
        recorded = self.summary["omissions"]
        for method in ("ink", "gaps"):
            rows = [(r["complete"][method], r["deleted"][method]) for r in self.omissions]
            for pair in rows:
                for result in pair:
                    self.assertTrue(0 <= result["localized"] <= result["flags"])
            wins = [a["localized"] == 0 and b["localized"] > 0 for a, b in rows]
            self.check_counts(self.omissions, wins, recorded[method])
            alarms = sum(a["flags"] > 0 for a, _ in rows)
            self.assertEqual(alarms, recorded[method]["complete_tables_with_flags"])
            self.assertEqual(sum(a["flags"] for a, _ in rows), recorded[method]["complete_flags"])
            extra = sum(b["flags"] - b["localized"] for _, b in rows)
            self.assertEqual(extra, recorded[method]["deleted_unmatched_flags"])
            if method == "ink":
                self.assertEqual(sum(wins) >= 30, recorded["localization_target_met"])
                self.assertEqual(alarms <= 1, recorded["control_target_met"])
