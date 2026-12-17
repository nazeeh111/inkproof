"""Tests for the comparison boundary and projection calculation. No downloads."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np
from fast import _projection
from PIL import Image
from reference import publisher
from run import read, validate
from scipy.stats import wasserstein_distance


class TestAdapter(unittest.TestCase):
    def record(self):
        return {
            "id": "page",
            "image": "page.png",
            "sha256": "x",
            "words": [{"id": "field", "text": "055.1", "box": [1, 1, 4, 5]}],
        }

    def test_only_supplied_fields(self):
        r = self.record()
        validate(r)
        for key in ("truth", "answer", "reference", "scores"):
            with self.assertRaises(ValueError):
                validate({**r, key: "p"})
            with self.assertRaises(ValueError):
                validate({**r, "words": [{**r["words"][0], key: "p"}]})
        with self.assertRaises(ValueError):
            validate({**r, "words": r["words"] * 2})

    def test_tampering_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "LICENSE").write_text("changed")
            with self.assertRaisesRegex(ValueError, "Changed source file"):
                publisher(root, root)

    def test_image_binding(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rec = self.record()
            with self.assertRaises(ValueError):
                read({**rec, "image": "../bad.png"}, root)
            image = Image.new("L", (5, 5), 127)
            path = root / "page.png"
            image.save(path)
            with self.assertRaises(ValueError):
                read(rec, root)
            rec["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(read(rec, root).tobytes(), image.tobytes())
            for box in [[0, 0, 50, 5], [4, 4, 0, 0], [-1, 0, 2, 3], [0, True, 1, 3]]:
                rec["words"][0]["box"] = box
                with self.assertRaises(ValueError):
                    read(rec, root)

    def test_discrete_projection(self):
        rng = np.random.default_rng(19)
        for h, w in [(2, 2), (18, 43), (24, 103), (42, 105), (5, 6501), (103, 15)]:
            src = rng.random((h, w)) > 0.36
            samples = rng.random((14, h, w)) > 0.38
            src[0, 0] = False
            samples[:, 0, 0] = False

            def hist(a, axis):
                v = np.sum(~a, axis=axis)
                bins = np.add.reduceat(v, np.arange(0, len(v), 4))
                return bins / bins.sum()

            expected = []
            for x in samples:
                scores = []
                for axis in (0, 1):
                    a, b = hist(src, axis), hist(x, axis)
                    grid = np.arange(len(a))
                    scores.append(1 / (1 + wasserstein_distance(grid, grid, a, b)))
                expected.append(np.mean(scores))
            np.testing.assert_allclose(_projection(src, samples), expected, atol=1e-9, rtol=0)


if __name__ == "__main__":
    unittest.main()
