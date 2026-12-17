"""Small, deterministic tests without any OCR models or external data."""

from __future__ import annotations

import itertools
import math
import unittest

import numpy as np

from .likelihood import check_frames, choices, encode, log_ctc


def enumerate_alignments(frames):
    """Independent oracle using the CTC collapse definition."""
    mass = {}
    for path in itertools.product(range(frames.shape[1]), repeat=len(frames)):
        output = tuple(k for k, _ in itertools.groupby(path) if k)
        p = math.prod(float(frames[t, k]) for t, k in enumerate(path))
        mass[output] = mass.get(output, 0.0) + p
    return mass


class CTCTests(unittest.TestCase):
    def test_all_short_paths(self):
        frames = np.array(
            [[0.6, 0.3, 0.1], [0.2, 0.2, 0.6], [0, 0.5, 0.5], [0.8, 0, 0.2], [0.1, 0.7, 0.2]]
        )
        for steps in range(6):
            matrix = frames[:steps]
            expected = enumerate_alignments(matrix)
            self.assertAlmostEqual(sum(expected.values()), 1)
            for length in range(6):
                for seq in itertools.product((1, 2), repeat=length):
                    got = log_ctc(matrix, list(seq))
                    p = expected.get(seq, 0)
                    self.assertAlmostEqual(got, math.log(p) if p else -math.inf, places=12)

    def test_repeated_label_and_blank(self):
        frames = np.array([[0, 1], [1, 0], [0, 1]], dtype=float)
        self.assertEqual(log_ctc(frames, [1, 1]), 0)
        self.assertEqual(log_ctc(frames, [1]), -math.inf)
        with self.assertRaises(ValueError):
            log_ctc(frames, [0])

    def test_very_small_likelihood(self):
        frames = np.tile([0.01, 0.99], (1000, 1))
        self.assertAlmostEqual(log_ctc(frames, []), 1000 * math.log(0.01), places=8)

    def test_bad_distributions(self):
        for values in ([0.6, 0.3], [1.1, -0.1], [1, math.nan], [2, 3]):
            with self.assertRaises(ValueError):
                check_frames(np.array([values]), 2)
        check_frames(np.array([[0.5, 0.5]]), 2)

    def test_choice(self):
        self.assertEqual(choices([-3, -4], [-1, -4], None), {"raw": "first", "adjusted": "second"})
        self.assertEqual(choices([-3, -3], [-1, -1], None), {"raw": "tie", "adjusted": "tie"})
        zero = encode(-math.inf)
        self.assertEqual(choices([zero, zero], [-1, -1], None)["raw"], "tie")
        self.assertEqual(choices([zero, -1], [-1, -1], None)["raw"], "second")
        self.assertEqual(
            choices([-3, -4], [zero, -1], "zero_denominator")["adjusted"], "unavailable"
        )
        self.assertEqual(choices(None, None, "alphabet")["raw"], "unavailable")
        with self.assertRaises(ValueError):
            choices([1, 0], [-1, -1], None)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        from .project import projection

        self.page = dict(id="x", sha256="1" * 64, family="demo", image="private-name.png")
        self.trial = dict(id="a", box=[0, 0, 1, 1], truth="1", foil="2", claim="2", kind="digit")
        self.query = projection(self.page, [self.trial])

    def test_no_answers_or_predictions(self):
        from .score import coordinates

        bare = coordinates(self.query)
        self.assertEqual(set(bare), {"id", "image", "sha256", "words"})
        self.assertEqual(bare["words"], [{"id": "a", "box": [0, 0, 1, 1]}])
        self.assertNotIn("private-name", self.query["image"])
        for key in ("truth", "foil", "claim", "text", "choice", "scores", "family", "engine"):
            with self.assertRaises(ValueError):
                coordinates({**self.query, key: "1"})
            with self.assertRaises(ValueError):
                coordinates(dict(self.query, words=[{**self.query["words"][0], key: "1"}]))

    def test_bad_query(self):
        from .score import coordinates

        for bad in (["0"], ["0", "0"], ["0", "1", "2"], ["1", "two"], "01"):
            with self.assertRaises(ValueError):
                coordinates(dict(self.query, words=[dict(self.query["words"][0], pair=bad)]))
        with self.assertRaises(ValueError):
            coordinates(dict(self.query, image="../source.png"))

    def test_fake_reader_cache_order_and_resume(self):
        from hashlib import sha256
        from types import SimpleNamespace

        from PIL import Image

        from .score import Scorer, restore
        from .shared import canonical, validate_page

        class Reader:
            alphabet = ["", "1", "2"]
            calls = 0

            def __init__(self):
                self.net = SimpleNamespace(run=lambda: [np.array([[[0.1, 0.7, 0.2]]])])

            def read(self, image):
                self.calls += 1
                self.net.run()
                return {"text": "2"}  # Would be wrong if consulted instead of the distribution.

        reader = Reader()
        scorer = Scorer(reader)
        image = Image.new("RGB", (1, 1))
        result = scorer.page(self.query, image)
        validate_page(self.query, result)
        self.assertEqual(reader.calls, 3)
        for pair, expected in ((["1", "2"], "first"), (["2", "1"], "second")):
            self.assertEqual(choices(*scorer.evaluate(image, pair))["raw"], expected)
        self.assertEqual(reader.calls, 5)
        self.assertEqual(scorer.evaluate(image, ["1", "3"])[2], "alphabet")
        self.assertEqual(scorer.evaluate(Image.new("RGB", (86, 1)), ["1", "2"])[2], "crop_width")
        result_hash = sha256(canonical(result).encode()).hexdigest()
        file = SimpleNamespace(
            read_bytes=lambda: canonical(dict(run="abc", page=result, sha256=result_hash)).encode()
        )
        new = Scorer(Reader())
        self.assertEqual(restore(new, self.query, file, "abc"), result)
        self.assertEqual(new.cache, scorer.cache)
        with self.assertRaises(ValueError):
            restore(new, self.query, file, "xyz")
        with self.assertRaises(ValueError):
            restore(new, dict(self.query, id="y"), file, "abc")
        result["words"][0]["choice"]["raw"] = "tie"
        with self.assertRaises(ValueError):
            validate_page(self.query, result)
        with self.assertRaises(ValueError):
            restore(new, self.query, file, "abc")


class AnalysisTests(unittest.TestCase):
    def test_paired_misses_and_intervals(self):
        from .analyze import bootstrap, summarize

        rows = [
            dict(family="quarter", inkproof="correct", raw="tie", adjusted="wrong", reason=None),
            dict(family="quarter", inkproof="tie", raw="correct", adjusted="correct", reason=None),
            dict(
                family="observatory",
                inkproof="correct",
                raw="unavailable",
                adjusted="unavailable",
                reason="alphabet",
            ),
        ]
        totals = summarize(rows)
        self.assertEqual(totals["n"], 3)
        self.assertEqual(totals["raw"]["strict_accuracy"], 1 / 3)
        self.assertEqual(totals["raw"]["ties"], 1)
        self.assertEqual(totals["adjusted"]["wrong"], 1)
        self.assertEqual(totals["raw"]["unavailable"], 1)
        self.assertEqual(totals["unavailable_reasons"], {"alphabet": 1})
        contrast = totals["paired"]["inkproof_minus_raw"]
        self.assertEqual(contrast["left_only"], 2)
        self.assertEqual(contrast["right_only"], 1)
        self.assertEqual(contrast["strict_difference"], 1 / 3)
        separate = bootstrap(rows)
        self.assertEqual(separate["paired"]["inkproof_minus_raw"], {"low": 0, "high": 1})
        merged = bootstrap(rows, merge_weather=True)
        self.assertEqual(merged["clusters"], ["weather"])
        self.assertEqual(merged["paired"]["inkproof_minus_raw"], {"low": 1 / 3, "high": 1 / 3})

    def test_match_frozen_pair_before_comparing(self):
        from .analyze import align
        from .project import pair

        trial = dict(id="abc", box=[2, 3, 4, 5], truth="03", foil="3")
        offered = pair("p", trial)
        word = dict(pair=offered)
        reference = dict(
            trial,
            family="series",
            closed_first=offered[0],
            closed_strict=True,
            closed_tie=False,
            closed_decision=False,
        )
        result = dict(reason=None, choice={"raw": "first", "adjusted": "second"})
        page = dict(family="series")
        row = align(page, trial, word, result, reference)
        self.assertEqual(row["inkproof"], "correct")
        self.assertEqual(row["raw"] == "correct", offered[0] == "03")
        self.assertEqual(row["adjusted"] == "correct", offered[1] == "03")
        for change in (
            dict(family="other"),
            dict(box=[2, 3, 4, 6]),
            dict(foil="2"),
            dict(closed_first=offered[1]),
            dict(closed_tie=True),
        ):
            with self.assertRaises(ValueError):
                align(page, trial, word, result, dict(reference, **change))
