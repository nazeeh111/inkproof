"""Local tests for the matched comparison. No study inputs or model required."""

import json
import math
import unittest
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from benchmarks.ctc.score import Scorer
from benchmarks.ctc.shared import canonical

from .score import BOX, aperture, compare, decisions, queries, verify


class PairTests(unittest.TestCase):
    def test_allowlist(self):
        job = dict(id="a" * 32, digits="007")
        order = (job["id"] + "\n").encode()
        self.assertEqual(list(queries(order, canonical(job).encode())), [job])
        for bad in (dict(id="b" * 32), dict(truth=2), dict(digits=7), dict(digits="００７")):
            with self.assertRaises(ValueError):
                list(queries(order, canonical(job | bad).encode()))
        with self.assertRaises(ValueError):
            list(queries(order + order, canonical(job).encode() * 2))

    def test_native_aperture(self):
        view = Image.new("RGB", (80, 44), "white")
        view.paste((23, 44, 61), BOX)
        self.assertEqual(aperture(view).tobytes(), bytes([23, 44, 61]) * (56 * 32))
        view.putpixel((68, 12), (254, 255, 255))
        with self.assertRaises(ValueError):
            aperture(view)

    def test_one_forward_pass_preserves_zeros_and_repeats(self):
        class Reader:
            alphabet = ["", "0", "7", "·", "."]
            calls = 0

            def __init__(self):
                frames = np.eye(5)[[1, 0, 1, 3, 2]]
                self.net = SimpleNamespace(run=lambda: [frames[None, ...]])

            def read(self, image):
                self.calls += 1
                self.net.run()
                return {"text": ".007"}

        reader = Reader()
        scorer = Scorer(reader)
        result = compare(scorer, Image.new("RGB", (56, 32)), "007")
        self.assertEqual(reader.calls, 1)
        self.assertFalse(scorer.cache)
        self.assertEqual(result["choice"], dict(raised=2, period=None, pooled=2))
        self.assertEqual(result["log_ctc"]["raised"], ["-inf", 0.0])
        self.assertEqual(result["log_ctc"]["period"], ["-inf", "-inf"])

    def test_pooled_uses_sum_and_log_domain(self):
        # The largest individual term favors position 0. Combined mass favors 2.
        a, b, c, d = [math.log(p) - 1000 for p in (0.4, 0.3, 0.01, 0.29)]
        self.assertEqual(
            decisions(dict(raised=[a, b], period=[c, d])), dict(raised=0, period=2, pooled=2)
        )
        self.assertEqual(
            decisions(dict(raised=None, period=[a, b])), dict(raised=None, period=0, pooled=None)
        )
        self.assertEqual(
            decisions(dict(raised=[b, a], period=[a, b])), dict(raised=2, period=0, pooled=None)
        )

    def test_verify_recomputes_decisions(self):
        job = dict(id="b" * 32, digits="001", sha256="a" * 64)
        raw = dict(raised=[-8, -7], period=[-7, -9])
        row = dict(job, log_ctc=raw, choice=decisions(raw))

        def check():
            ledger = canonical(row).encode()
            meta = dict(fields=1, lock_sha256="test", predictions_sha256=sha256(ledger).hexdigest())
            files = {"runtime.json": json.dumps(meta).encode(), "predictions.jsonl": ledger}
            with patch.object(Path, "read_bytes", lambda path: files[path.name]):
                return verify(Path("run"), [job], "test")

        self.assertEqual(check()["fields"], 1)
        row["choice"]["raised"] = 0
        with self.assertRaises(ValueError):
            check()
