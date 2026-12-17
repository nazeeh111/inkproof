"""Negative controls on real records and hand-computable statistical boundaries."""

import json
import unittest
from unittest.mock import patch

from . import audit

RESULTS = audit.B / "results"


def mutated(file, change):
    """Change parsed objects after digest checks. All archive files stay read-only."""
    read = audit.read

    def intercept(path):
        records = read(path)
        if path == file:
            change(records)
        return records

    return patch.object(audit, "read", intercept)


class IntegrityTests(unittest.TestCase):
    def test_field_mutations(self):
        source = RESULTS / "development"
        mutations = {
            "truth": lambda r: r[0].update(truth="100.00"),
            "geometry": lambda r: r[0].update(box=[1, 2, 3, 4]),
            "pair order": lambda r: r[0].update(closed_first=r[0]["foil"]),
            "confidence": lambda r: r[125].update(confidence=0),
            "duplicate": lambda r: r.__setitem__(-1, r[-2]),
            "omission": lambda r: r.pop(),
        }
        for name, change in mutations.items():
            with (
                self.subTest(name=name),
                mutated(source / "fields.jsonl", change),
                self.assertRaises(AssertionError),
            ):
                audit.validate("development", source, RESULTS / "captures/development")

    def test_vfv_mutations(self):
        source = RESULTS / "primary"
        mutations = {
            "candidate": lambda d: d[0]["words"][0].update(text="wrong"),
            "geometry": lambda d: d[0]["words"][0].update(box=[1, 2, 3, 4]),
            "viewer": lambda d: d[0]["words"][0].update(anomaly=0),
            "export": lambda d: d[0]["words"][0].update(export_anomaly=0),
            "page digest": lambda d: d[0].update(sha256="0" * 64),
            "duplicate": lambda d: d[0]["words"].append(d[0]["words"][0]),
        }
        for name, change in mutations.items():
            with (
                self.subTest(name=name),
                mutated(source / "vfv.jsonl", change),
                self.assertRaises(AssertionError),
            ):
                audit.validate("primary", source, RESULTS / "captures/primary")

    def test_vfv_missing_score_is_retained(self):
        source = RESULTS / "primary"

        def fail(docs):
            docs[0]["words"][0].update(anomaly=None, export_anomaly=None, error="ValueError")

        with mutated(source / "vfv.jsonl", fail):
            records, _, missing = audit.validate("primary", source, RESULTS / "captures/primary")
        self.assertEqual((len(records["controlled"]), missing), (1402, 1))
        for key in ("vfv", "vfv_export"):
            self.assertEqual(records["controlled"][0]["scores"][key], 0.5)

    def test_calibrator_cannot_use_changed_inputs(self):
        with (
            patch.dict(audit.FIT["inputs"], {"development": "0" * 64}),
            self.assertRaises(AssertionError),
        ):
            audit.integrity()


class StatisticsTests(unittest.TestCase):
    def test_review_ties_and_abstentions(self):
        rows = [
            dict(
                scores={"inkproof": 1}, truth="3", claim=claim, status=status, suggestion=suggestion
            )
            for claim, status, suggestion in (
                ("8", "flag", "3"),
                ("3", "flag", "8"),
                ("8", "abstain", None),
                ("3", "supported", None),
            )
        ]
        for ordered in [rows, rows[::-1]]:
            self.assertEqual(
                audit.rank(ordered),
                dict(ap=0.5, prevalence=0.5, recall_at_10=0.1, effort_at_80=0.8),
            )
        d = audit.decisions(rows)
        self.assertEqual((d["false_correction_rate"], d["precision"], d["recall"]), (0.5, 0.5, 0.5))
        self.assertEqual((d["coverage"], d["selective_accuracy"]), (0.75, 2 / 3))
        self.assertIsNone(audit.rank([rows[-1]])["ap"])
        self.assertIsNone(audit.decisions([])["coverage"])

    def test_best_independent_comparator_can_change_between_draws(self):
        rows = []
        for family in ("a", "b"):
            for bad in (0, 1):
                scores = dict(
                    inkproof=0,
                    ppocr=bad if family == "a" else 1 - bad,
                    tesseract=bad if family == "b" else 1 - bad,
                    augmented=bad,
                )
                rows.append(
                    dict(family=family, scores=scores, truth="0", claim=str(bad), status="abstain")
                )
        stats = audit.bootstrap(rows)
        self.assertEqual(stats["gain_over_max"], dict(valid=4000, draws=4000, low=-0.5, high=0.0))
        self.assertEqual(stats["precision"]["valid"], 0)
        self.assertIsNone(stats["selective_accuracy"]["low"])

    def test_calibration_boundaries(self):
        inputs = [dict(truth="0", claim="0") for _ in range(5)]
        with patch.object(audit, "probability", side_effect=[0.0, 0.099, 0.1, 0.9, 1.0]):
            report = audit.reliability(inputs, "independent")
        self.assertEqual([b["n"] for b in report["bins"]], [2, 1, 0, 0, 0, 0, 0, 0, 0, 2])
        self.assertAlmostEqual(report["ece"], 2.099 / 5)
        self.assertAlmostEqual(report["brier"], (0.099**2 + 0.1**2 + 0.9**2 + 1) / 5)

    def test_criteria_at_boundaries(self):
        summary = json.loads((RESULTS / "primary/metrics.json").read_bytes())
        c = summary["controlled"]
        c["ranking"].update(ap=0.90, effort_at_80=0.25)
        c["decisions"].update(
            n=500,
            precision=0.98,
            recall=0.70,
            coverage=0.50,
            selective_accuracy=0.99,
            false_correction_rate=0.005,
        )
        c["calibration"]["ece"] = 0.05
        c["series_intervals"]["gain_over_max"]["low"] = 1e-6
        summary["throughput"]["steady_wall_fields_s"] = 10
        a = summary["agreement"]["decisions"]
        a.update(errors=30, precision=0.95, recall=0.50)
        self.assertTrue(all(audit.targets(summary).values()))
        c["series_intervals"]["gain_over_max"]["low"] = 0
        self.assertFalse(audit.targets(summary)["primary_ranking"])
        a.update(errors=29)
        self.assertIsNone(audit.targets(summary)["natural_consensus"])


class EquivalenceTests(unittest.TestCase):
    def test_identical_readings_and_equivalent_minus_signs(self):
        from PIL import Image

        from .replay import source_sdk

        sdk = source_sdk()
        catalog = audit.B / audit.CATALOG["generated-dev"]
        families = set()
        for page in audit.read(catalog):
            if page["condition"] != "print":
                continue
            word = next(w for w in page["words"] if w["text"].startswith("-"))
            a = word["text"]
            b = "−" + a[1:]
            with Image.open(catalog.parent / page["image"]) as image:
                for left, right in ((a, a), (a, b), (b, a)):
                    with self.subTest(family=page["family"], left=left, right=right):
                        result = sdk.duel(image, word["box"], left, right)
                        self.assertEqual(result["status"], "abstain")
                        self.assertEqual(result["preference"], 0)
                        self.assertIs(result["visible_difference"], False)
            families.add(page["family"])
        self.assertEqual(len(families), 5)


if __name__ == "__main__":
    unittest.main()
