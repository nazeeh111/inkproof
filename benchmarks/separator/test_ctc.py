"""Independent alignment oracle and input-boundary tests for separator CTC."""

from __future__ import annotations

import json
import math
import re
import tempfile
import unittest
from collections import Counter
from itertools import groupby, product
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, UnidentifiedImageError

if __package__:
    from . import ctc
else:
    import ctc

# Deliberately interleaved tokens, including two forbidden characters.
ALPHABET = ("", *"X7.061,283·594١")
PATTERN = re.compile(r"([0-9]+)(?:[,.·]([0-9]+))?")


def frames(rows):
    matrix = np.zeros((len(rows), len(ALPHABET)))
    for i, row in enumerate(rows):
        for symbol, weight in row.items():
            matrix[i, ALPHABET.index(symbol)] = weight / sum(row.values())
    return matrix


def oracle(rows):
    """Enumerate positive-probability paths. Use integer arithmetic until division."""
    totals = Counter()
    denominator = math.prod(sum(row.values()) for row in rows)
    for path in product(*(row.items() for row in rows)):
        symbols, weights = zip(*path, strict=True)
        # Collapse equal adjacent frame labels first. Empty blanks then vanish.
        text = "".join(label for label, _ in groupby(symbols))
        if match := PATTERN.fullmatch(text):
            left, right = match.groups()
            count = len(left) + len(right or "")
            slot = len(left) if right else 0
            totals[count, slot] += math.prod(weights)
    return totals, denominator


class Forward(unittest.TestCase):
    def compare(self, rows):
        totals, denominator = oracle(rows)
        f = frames(rows)
        selected = f[:, ctc._columns(ALPHABET)]
        for n in range(2, 7):
            expected = [totals[n, k] / denominator for k in range(n)]
            masses = ctc.slot_log_masses(f, ALPHABET, n)
            exact = ctc._exact_log_masses(selected, *ctc._grammar(n))
            np.testing.assert_allclose(np.exp(masses), expected, atol=0, rtol=2e-13)
            np.testing.assert_allclose(np.exp(exact), expected, atol=0, rtol=2e-13)

    def test_all_paths_with_blank_two_digits_all_marks_and_noise(self):
        rows = [
            {s: 1 + (3 * i + j + i * j) % 11 for j, s in enumerate(("", *"19,.·X"))}
            for i in range(6)
        ]
        for t in range(1, len(rows) + 1):
            self.compare(rows[:t])

    def test_all_paths_through_nine_frames(self):
        # At nine frames the same trace can include repeated digits, a mark
        # run and a trailing blank even for six-digit outputs.
        rows = [{"": 1, "0": 2 + i, "7": 10 - i, ",.·"[i % 3]: 2 + i % 2} for i in range(9)]
        self.compare(rows)

    def test_deterministic_paths(self):
        for path, n, expected in [
            ("11", 2, None),
            ("_11__111_", 2, 0),
            ("_11,,,111_", 2, 1),
            ("00··0", 2, 1),
            ("0..0", 2, 1),
            ("00_0.0", 3, 2),
            ("0.._..0", 2, None),
            ("1,.2", 2, None),
            (".12", 2, None),
            ("12·", 2, None),
            ("1X2", 2, None),
            ("١2", 2, None),
            ("012345", 6, 0),
            ("0.12345", 6, 1),
            ("01234,5", 6, 5),
            ("0123·456", 6, None),
        ]:
            with self.subTest(path=path):
                f = frames([{c if c != "_" else "": 1} for c in path])
                result = ctc.summarize(ctc.slot_log_masses(f, ALPHABET, n))
                self.assertEqual(result["slot"], expected)
                self.assertEqual(
                    result["log_mass"], [0.0 if k == expected else None for k in range(n)]
                )
                self.assertEqual(result["top_mass"], 1.0 if expected is not None else None)
                self.assertEqual(result["entropy"], 0.0 if expected is not None else None)
                json.dumps(result, allow_nan=False)

    def test_punctuation_marginal_can_beat_greedy(self):
        f = frames([{"1": 34, "2": 33, "3": 33}, {"": 4, ",": 2, ".": 2, "·": 2}, {"9": 1}])
        self.assertEqual(
            ctc.greedy(f, ALPHABET), {"text": "19", "confidence": 0.67, "glyph_scores": [0.34, 1.0]}
        )
        result = ctc.summarize(ctc.slot_log_masses(f, ALPHABET, 2))
        self.assertEqual(result["slot"], 1)
        self.assertAlmostEqual(result["top_mass"], 0.6)
        self.assertAlmostEqual(result["entropy"], -0.6 * math.log(0.6) - 0.4 * math.log(0.4))

    def test_ties_and_strict_winner(self):
        f = frames([{"1": 1}, {"": 1, ".": 1}, {"9": 1}])
        result = ctc.summarize(ctc.slot_log_masses(f, ALPHABET, 2))
        self.assertIsNone(result["slot"])
        self.assertEqual(result["top_mass"], 0.5)
        self.assertAlmostEqual(result["entropy"], math.log(2))
        self.assertIsNone(ctc.summarize([-math.inf, -1000, -1000])["slot"])
        self.assertEqual(ctc.summarize([-1, math.nextafter(-1, 0)])["slot"], 1)

    def test_symmetry_roundoff_and_a_close_real_difference(self):
        # With three equiprobable digits and marks, the two marked positions
        # have equal mass, although logaddexp can round them differently.
        f = frames([dict.fromkeys("123,.·", 1)] * 4)
        logs = ctc.slot_log_masses(f, ALPHABET, 3)
        self.assertGreater(logs[1], logs[0])
        self.assertEqual(logs[1], logs[2])
        self.assertIsNone(ctc.summarize(logs)["slot"])
        # A genuinely unequal pair within the recomputation guard must win.
        f = frames([{"1": 1}, {"": 10**13 + 1, ".": 10**13}, {"9": 1}])
        self.assertEqual(ctc.summarize(ctc.slot_log_masses(f, ALPHABET, 2))["slot"], 0)
        # Both complete paths can underflow while retaining equal mass.
        rows = [{"1": 1}, {"": 1, ".": 1}, {"9": 1}] + [{"": 1, "X": 10**20 - 1}] * 20
        logs = ctc.slot_log_masses(frames(rows), ALPHABET, 2)
        self.assertAlmostEqual(logs[0], 20 * math.log(1e-20) - math.log(2))
        self.assertEqual(logs[0], logs[1])
        self.assertIsNone(ctc.summarize(logs)["slot"])

    def test_low_mass_padding_and_dominant_repeat(self):
        # Only one path survives. Every low-probability padded frame counts.
        rows = [{c: 1, "X": 10**14 - 1} for c in "123,456"] + [{"": 1, "X": 10**14 - 1}] * 200
        result = ctc.summarize(ctc.slot_log_masses(frames(rows), ALPHABET, 6))
        self.assertEqual(result["slot"], 3)
        self.assertAlmostEqual(result["log_mass"][3], len(rows) * math.log(1e-14))
        self.assertEqual(result["top_mass"], 1.0)
        # Subtracting the probability of 11 from the first frame's total
        # would round to zero, losing the only valid two-digit spelling 91.
        f = frames([{"1": 10**30, "9": 1}, {"1": 1}])
        self.assertAlmostEqual(ctc.slot_log_masses(f, ALPHABET, 2)[0], math.log(1e-30))

    def test_invalid_frames_alphabet_and_counts(self):
        f = frames([{"0": 1}, {"1": 1}])
        for bad in (f[:0], f[:, :-1], f * 0.5, -f, np.full_like(f, np.nan)):
            with self.assertRaises(ValueError):
                ctc.slot_log_masses(bad, ALPHABET, 2)
        for n in (True, 1, 7, 2.0):
            with self.assertRaises(ValueError):
                ctc.slot_log_masses(f, ALPHABET, n)
        for bad in (("0", *ALPHABET[1:]), (*ALPHABET[:-1], "0")):
            with self.assertRaises(ValueError):
                ctc.slot_log_masses(f, bad, 2)


class Catalog(unittest.TestCase):
    def temporary_file(self, suffix):
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as stream:
            path = Path(stream.name)
        self.addCleanup(path.unlink, missing_ok=True)
        return path

    def setUp(self):
        self.catalog = self.temporary_file(".jsonl")
        self.root = self.catalog.parent
        self.out = self.temporary_file(".jsonl")
        self.out.unlink()
        self.image = self.temporary_file(".png")
        Image.new("RGBA", (5, 3), (1, 2, 3, 0)).save(self.image)
        self.row = {"id": "first", "image": self.image.name, "n_digits": 2}

    def write(self, *rows):
        self.catalog.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_allowlist_and_integrity(self):
        self.write(self.row)
        self.assertEqual(ctc.catalog(self.catalog), [("first", self.image.resolve(), 2)])
        for change in (
            {"label": 1},
            {"text": "19"},
            {"n_digits": 3.0},
            {"image": str(self.image)},
            {"image": "../missing.png"},
            {"image": "missing.png"},
            {"id": 1},
        ):
            self.write(self.row | change)
            with self.assertRaises(ValueError):
                ctc.catalog(self.catalog)
        self.write(self.row, self.row)
        with self.assertRaises(ValueError):
            ctc.catalog(self.catalog)
        self.catalog.write_text('{"id":"a","id":"b","image":"crop.png","n_digits":2}')
        with self.assertRaises(ValueError):
            ctc.catalog(self.catalog)
        with patch.object(ctc, "MODEL", self.image.name), self.assertRaises(RuntimeError):
            ctc.PPReader(self.root)

    def test_only_pixels_and_count_reach_scorer(self):
        self.write(self.row)
        with patch.object(ctc, "PPReader") as reader:
            reader.return_value.read.return_value = {"slot": 0}
            ctc.score(self.root, self.catalog, self.out)
            call = reader.return_value.read.call_args
            self.assertEqual(call.kwargs, {})
            image, n_digits = call.args
            self.assertEqual(n_digits, 2)
            self.assertEqual(image.size, (5, 3))
            self.assertEqual(image.getpixel((0, 0)), (255, 255, 255))
            initial = self.out.read_bytes()
            self.assertEqual(json.loads(initial)["id"], "first")
            with self.assertRaises(FileExistsError):
                ctc.score(self.root, self.catalog, self.out)
            self.assertEqual(self.out.read_bytes(), initial)

    def test_failed_second_crop_does_not_publish_a_partial_file(self):
        invalid = self.temporary_file(".png")
        self.write(self.row, self.row | {"id": "second", "image": invalid.name})
        with patch.object(ctc, "PPReader") as reader:
            reader.return_value.read.return_value = {"slot": 0}
            with self.assertRaises(UnidentifiedImageError):
                ctc.score(self.root, self.catalog, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
