"""Exercise the full projection and joins with a constant mock score in memory."""

from __future__ import annotations

import random
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock

import analyze
import engine
import ledger
import plan
import project
import recover


class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path("benchmarks")
        cls.queries = [row for _, row in project.project(cls.root, "primary")]

    def test_inputs(self):
        digest = sha256()
        for query in self.queries:
            ledger.unpack(query)
            digest.update(ledger.encode(query) + b"\n")
        self.assertEqual(digest.hexdigest(), ledger.PINS["primary"])
        self.assertEqual(sum(len(q["texts"]) for q in self.queries), 3772)

    def test_no_decisions(self):
        fake = {i: [0.5] * len(q["texts"]) for i, q in enumerate(self.queries)}
        with self.assertRaises(ValueError):
            analyze.join(self.root, self.queries, {0: fake[0]})
        sample = analyze.join(self.root, self.queries, fake)
        result = analyze.summarize(self.root, *sample, intervals=False)
        closed = result["closed"]
        self.assertEqual(closed["jev_ties"], 1402)
        self.assertEqual(
            closed["strict_correct"], {"inkproof": 1265, "raw": 1323, "adjusted": 1324, "jev": 0}
        )
        dis = result["natural_disagreements"]
        self.assertEqual((dis["n"], dis["ties"], dis["neither_candidate_correct"]), (635, 635, 347))
        for track, n, wrong in (
            ("controlled", 1402, 279),
            ("ppocr", 1402, 385),
            ("tesseract", 1402, 661),
            ("agreement", 767, 32),
            ("high_agreement", 658, 12),
        ):
            group = result[track]
            self.assertEqual((group["n"], group["wrong"]), (n, wrong))
            self.assertAlmostEqual(group["methods"]["jev"]["ap"], wrong / n)
            self.assertEqual(group["jev_below_half"]["unflagged_errors"], wrong)

    def test_lossless_six_jobs(self):
        rng = random.Random(55)
        sample = [[rng.random() for _ in q["texts"]] for q in self.queries]
        files = []
        for job in plan.plan("primary", "0", "234", "6"):
            end = job["start"] + job["count"]
            handles = []
            for start in range(job["start"], end, ledger.BLOCK):
                record = {
                    "panel": "primary",
                    "query": ledger.PINS["primary"],
                    "code": ledger.identity(),
                    "runtime": {"test": True},
                    "start": start,
                    "scores": sample[start : min(start + ledger.BLOCK, end)],
                    "probes": engine.REFERENCE,
                    "seconds": 1.0,
                }
                handles.append(ledger.token(record))
            self.assertLessEqual(len(handles), 5)
            path = Mock()
            path.read_text.return_value = "\n".join(handles)
            files.append(path)
        self.assertEqual(len(files), 6)
        random_order = [files[j] for j in [3, 5, 2, 0, 4, 1]]
        received = ledger.recover(random_order, self.queries, "primary")
        self.assertEqual(received, dict(enumerate(sample)))
        partial = ledger.recover(files[:2] + files[3:], self.queries, "primary")
        self.assertEqual(
            recover.ranges(i for i in range(len(sample)) if i not in partial), [[468, 702]]
        )
        for bad in ("0.1", "-1", "241", "$(command)", ""):
            with self.assertRaises(ValueError):
                plan.plan("primary", "0", bad, "1")


if __name__ == "__main__":
    unittest.main()
