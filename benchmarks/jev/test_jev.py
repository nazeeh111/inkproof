"""Interface and integrity tests without downloads, sockets or weights."""

from __future__ import annotations

import base64
import io
import random
import unittest
from pathlib import Path
from unittest.mock import Mock

import engine
import ledger
import project
import recover
import score
from PIL import Image


class TestJev(unittest.TestCase):
    def setUp(self):
        self.crop = Image.new("RGB", (56, 32), (120, 150, 200))
        self.query = project.query(self.crop, project.options("003"))

    def test_projection(self):
        im, texts = ledger.unpack(self.query)
        self.assertEqual(im.tobytes(), self.crop.tobytes())
        self.assertEqual(texts, ["·003", "00·3"])
        self.assertEqual(project.query(self.crop, ["a", "b", "a"])["texts"], ["a", "b"])
        for bad in (
            dict(self.query, answer=0),
            dict(self.query, rgb="YQ=="),
            dict(self.query, size=[57, 32]),
            dict(self.query, texts=["003", "003"]),
            dict(self.query, texts=["3", ""]),
        ):
            with self.assertRaises(ValueError):
                ledger.unpack(bad)

    def test_contract(self):
        data = engine.body(b"source", "·0 03", b"render")
        self.assertEqual(data["state"], "·0 03")
        self.assertEqual(
            [base64.b64decode(value.split(",")[1]) for value in data["files"]],
            [b"source", b"render"],
        )
        self.assertEqual(
            data["questions"],
            {"consistency": {"type": "choice", "criteria": {"0": None, "1": None}}},
        )
        self.assertEqual(set(data), {"state", "files", "questions"})

    def test_classifier(self):
        def parse(value):
            return engine.parse({"answers": {"consistency": {"probabilities": value}}})

        self.assertEqual(parse({"1": 0.125, "0": 0.875}), 0.125)
        for bad in (
            {"1": 0},
            {"1": 1.5, "0": -0.5},
            {"1": False, "0": 1.0},
            {"1": 0.5, "0": 0.6},
            {"1": float("nan"), "0": 0.2},
            {"1": 0.5, "0": 0.5, "2": 0},
        ):
            with self.assertRaises(ValueError):
                parse(bad)
        engine.check_probes(engine.REFERENCE)
        with self.assertRaises(ValueError):
            engine.check_probes([0.00702, 0.93552, 0.00116])

    def test_two_calls_one_crop(self):
        font = engine.font_for(Path("src/inkproof/assets/Tinos.ttf"))
        infer = Mock(side_effect=[0.3, 0.8])
        self.assertEqual(score.evaluate(self.query, font, infer), [0.3, 0.8])
        a, b = [call.args for call in infer.call_args_list]
        self.assertEqual(a[0], b[0])
        with Image.open(io.BytesIO(a[0])) as im:
            self.assertEqual(im.tobytes(), self.crop.tobytes())
        self.assertEqual([a[1], b[1]], self.query["texts"])
        self.assertNotEqual(a[2], b[2])

    def test_recovery(self):
        original = {
            "start": 1,
            "scores": [[0.3, 0.8]],
            "seconds": 1.2,
            "runtime": {},
            "code": ledger.identity(),
            "panel": "smoke",
            "query": ledger.PINS["smoke"],
            "probes": engine.REFERENCE,
        }
        token = ledger.token(original)
        self.assertEqual(ledger.decode(token), original)
        fake = Mock()
        fake.read_text.return_value = "::notice title=Jev 1-2::" + token + "\n"
        queries = [self.query] * 2
        self.assertEqual(ledger.recover([fake], queries, "smoke"), {1: [0.3, 0.8]})
        self.assertEqual(recover.ranges([0, 1, 3, 4, 5, 7]), [[0, 2], [3, 6], [7, 8]])
        with self.assertRaises(ValueError):
            ledger.recover([fake, fake], queries, "smoke")
        with self.assertRaises(ValueError):
            ledger.decode(token[:5] + "0" * 64 + token[69:])
        for bad in (
            dict(original, start=2),
            dict(original, code="wrong"),
            dict(original, query="wrong"),
            dict(original, scores=[[0.5]]),
            dict(original, scores=[[1.0, float("nan")]]),
        ):
            with self.assertRaises(ValueError):
                ledger.check(bad, queries, "smoke")
        rng = random.Random(3)
        full = dict(
            original, scores=[[rng.random() for _ in range(4)] for _ in range(ledger.BLOCK)]
        )
        self.assertEqual(ledger.decode(ledger.token(full)), full)


if __name__ == "__main__":
    unittest.main()
