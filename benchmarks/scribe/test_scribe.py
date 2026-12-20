# SPDX-License-Identifier: Apache-2.0
"""Check the archived ledgers and joins without native binaries, models or network."""

from __future__ import annotations

import json
import unittest
from hashlib import sha256

from benchmarks.ctc.project import cohort, projection

from . import analyze as a
from .cases import B, real_cases, relay_cases

RECORDS = a.HERE / "records"


def read(path):
    return json.loads(path.read_bytes())


class Scores(unittest.TestCase):
    def test_malformed(self):
        query = next(relay_cases())[1]
        page = a.verify(RECORDS / "relay", [query], True)[0]
        row = page["words"][0]
        box = query["words"][0]["box"]
        for patch in (
            {"width": [0, float("nan")]},
            {"nominal": row["nominal"][:-1]},
            {"geometry": dict(row["geometry"], baseline=-1)},
            {"best": [[1, 0, 0, 0], row["best"][1]]},
            {"best": [[0, 0, 3, 0], row["best"][1]]},
        ):
            with self.assertRaises(ValueError):
                a.validate_scores(dict(row, **patch), box)
        query["words"][0]["pair"].reverse()
        with self.assertRaisesRegex(ValueError, "queries"):
            a.verify(RECORDS / "relay", [query], True)

    def test_decisions(self):
        scores = dict(
            nominal=[[0.3, 0.4], [0.5, 0.2]] + [[0.6, 0.6]] * 6,
            best=[[0.1, 0, 0, 1], [0.1, 1, 1, 1]],
            width=[0.3, 0.3],
        )
        self.assertEqual(a.page_font([scores]), 1)
        self.assertEqual(
            a.decisions(scores, 1),
            {
                "scribe": "first",
                "page_font": "second",
                "font_only": "second",
                "fit": "tie",
                "full_width": "tie",
            },
        )
        unavailable = a.decisions({"reason": "no measurable ink"}, 0)
        self.assertEqual(set(unavailable.values()), {"unavailable"})
        rows = [{"k": x} for x in ("correct", "wrong", "tie", "unavailable")]
        self.assertEqual(a.summary(rows, ["k"])["k"]["strict_accuracy"], 0.25)

    def test_relay(self):
        result = a.relay(RECORDS / "relay")
        self.assertEqual(result, read(RECORDS / "relay/metrics.json"))
        self.assertEqual(result["changed_pixels"], 46)
        self.assertTrue(result["rows"]["upstream"]["equal_binary"])
        self.assertFalse(result["rows"]["192"]["equal_binary"])
        cross = read(RECORDS / "relay/crossed.json")
        ledger = read(RECORDS / "relay/scores.jsonl")
        probes = [r["thresholds"][a.THRESHOLDS.index(cross["threshold"])] for r in ledger["words"]]
        self.assertEqual([p["binary"] for p in probes], cross["masks"])
        self.assertEqual([p["geometry"] for p in probes], cross["geometry"])
        matrix = cross["nimbus_by_image_then_geometry"]
        self.assertEqual([matrix[k][k] for k in (0, 1)], [r["nominal"][0] for r in probes])
        # At threshold 192, moving only the fitted geometry changes the preference.
        for row in matrix:
            self.assertLess(row[0][1], row[0][0])
            self.assertLess(row[1][0], row[1][1])

    def test_selected(self):
        result = a.secondary(RECORDS / "cases")
        self.assertEqual(result, read(RECORDS / "cases/metrics.json"))
        self.assertEqual((result["spacing_only"]["n"], result["other"]["n"]), (12, 20))
        self.assertEqual(result["high_shared"]["n"], 12)
        self.assertEqual(result["cases"]["quarter-18-r03c08"]["picks"]["scribe"], "·197")
        self.assertEqual(result["cases"]["wsp887-144-r14c04"]["picks"]["scribe"], "5.87")

    def test_development(self):
        queries = [projection(*item) for item in cohort(B / "corpus/dev.jsonl", True)]
        pages = a.verify(RECORDS / "dev", queries)
        self.assertEqual(len(pages[0]["words"]), 6)
        for _, query, _ in [*real_cases(), *relay_cases()]:
            self.assertEqual(set(query), {"id", "image", "sha256", "words"})
            for word in query["words"]:
                self.assertEqual(set(word), {"id", "box", "pair"})

    def test_mark_rule_is_symmetric(self):
        for x, y, mark in (
            ("·119", "119", True),
            ("4.4", "44", True),
            ("-99", "99", True),
            ("52", "25", False),
            ("91", "92", False),
            ("111", "11", False),
            ("2.2", "2·2", False),
            ("2.", "2-1", False),
        ):
            self.assertEqual(a.mark_insert([x, y]), mark)
            self.assertEqual(a.mark_insert([y, x]), mark)

    def test_primary(self):
        result = a.primary(RECORDS / "primary")
        self.assertEqual(result, read(RECORDS / "primary/metrics.json"))
        post = result["posthoc"]
        self.assertEqual((post["single_mark"]["n"], post["other"]["n"]), (373, 1029))
        self.assertEqual(post["single_mark"]["scribe"]["correct"], 357)
        self.assertEqual(post["other"]["raw"]["correct"], 1029)
        self.assertEqual(
            post["using_on_marks"]["scribe"]["overall"],
            dict(n=1402, correct=1386, gains=74, losses=11),
        )
        totals = result["overall"]
        self.assertEqual(
            [totals[k]["correct"] for k in ("inkproof", "raw", "adjusted")], [1265, 1323, 1324]
        )
        self.assertEqual(sum(r["n"] for r in result["by_edit"].values()), 1402)
        for pair in totals["paired"].values():
            self.assertEqual(
                sum(pair[k] for k in ("both", "neither", "left_only", "right_only")), 1402
            )

    def test_native_path(self):
        checks = read(RECORDS / "audit.json")["audits"]
        for key, audit in zip(("dev", "relay", "cases", "primary"), checks, strict=True):
            original = read(RECORDS / key / "runtime.json")
            rows = map(json.loads, (RECORDS / key / "scores.jsonl").read_bytes().splitlines())
            self.assertEqual(original["queries_sha256"], audit["queries_sha256"])
            for page, native in zip(rows, audit["pages"], strict=True):
                self.assertEqual(
                    (page["id"], page["binary_sha256"]), (native["id"], native["binary_sha256"])
                )
                scores = [r["nominal"][0] if "nominal" in r else None for r in page["words"]]
                self.assertEqual(native["pairs"], len(scores))
                self.assertEqual(native["checked"], sum(p is not None for p in scores))
                serialized = json.dumps(scores, separators=(",", ":"), allow_nan=False).encode()
                self.assertEqual(sha256(serialized).hexdigest(), native["scores_sha256"])


if __name__ == "__main__":
    unittest.main()
