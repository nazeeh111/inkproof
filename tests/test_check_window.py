"""Exhaustively compare the checker with a tiny, direct endpoint oracle."""

import json
import subprocess
import sys
import tempfile
import unittest
from base64 import b64encode
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

from tools import check_window


def _encode(data):
    return b64encode(bytes(data)).decode("ascii")


def _probes(data, width, paper, rounding):
    """Direct 3x3 convolution and half steps, indexed by view then pixel."""
    height = len(data) // width
    kernel = [2401, 7742, 2401, 7742, 24964, 7742, 2401, 7742, 2401]

    def fold(x, size):
        return 0 if size == 1 else min(abs(x), 2 * (size - 1) - x)

    def sample(x, y):
        return data[y * width + x] if 0 <= x < width and 0 <= y < height else paper

    def half(total):
        return round(total / 2) if rounding == "half_even" else int(total / 2 + 0.5)

    points = list(product(range(height), range(width)))
    probes = [data]
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        probes.append([half(sample(x, y) + sample(x + dx, y + dy)) for y, x in points])
    blurred = []
    for y, x in points:
        area = [
            sample(fold(x + dx, width), fold(y + dy, height))
            for dy, dx in product(range(-1, 2), repeat=2)
        ]
        blurred.append(int(sum(k * p for k, p in zip(kernel, area, strict=True)) / 65536 + 0.5))
    return [*probes, blurred]


def _receipt(source, a, b, width, paper, window, tol=0, sign=1, rounding="half_up"):
    left, top, right, bottom = window
    endpoints, crop = [], []
    for i, v in enumerate(source):
        y, x = divmod(i, width)
        if left <= x < right and top <= y < bottom:
            endpoints.append({max(0, v - tol), min(255, v + tol)})
            crop.append(v)
        else:
            endpoints.append((0, 255))
    u, v = _probes(a, width, paper, rounding), _probes(b, width, paper, rounding)
    completions = list(product(*endpoints))
    bounds = []
    for j in range(6):
        for k in range(j, 6):
            bounds.append(
                min(
                    sign
                    * sum(
                        (x - u[j][i]) * (x - u[k][i]) - (x - v[j][i]) * (x - v[k][i])
                        for i, x in enumerate(completion)
                    )
                    for completion in completions
                )
            )
    return {
        "schema": "inkproof.window/1",
        "box": [13, 20, 13 + width, 20 + len(source) // width],
        "window": [13 + left, 20 + top, 13 + right, 20 + bottom],
        "labels": ["1", "I"],
        "templates": [_encode(a), _encode(b)],
        "paper": paper,
        "rounding": rounding,
        "pixels": _encode(crop),
        "crop_sha256": sha256(bytes(crop)).hexdigest(),
        "witness_source_sha256": sha256(bytes(source)).hexdigest(),
        "tolerance": tol,
        "preference": sign,
        "lower_bounds": bounds,
    }


class TestChecker(unittest.TestCase):
    def test_every_tiny_rectangle_and_completion(self):
        a = [119, 5, 31, 0]
        b = [119, 250, 255, 230]
        outcomes = set()
        for w in (1, 2, 4):
            boxes = product(combinations(range(w + 1), 2), combinations(range(len(a) // w + 1), 2))
            for (x0, x1), (y0, y1) in boxes:
                for tol, sign, mode in product((0, 4), (-1, 1), ("half_up", "half_even")):
                    window = x0, y0, x1, y1
                    receipt = _receipt(b if sign == 1 else a, a, b, w, 127, window, tol, sign, mode)
                    gap = min(receipt["lower_bounds"])
                    outcomes.add(gap > 0)
                    if gap <= 0:
                        with self.assertRaisesRegex(ValueError, "Strict preference"):
                            check_window.check(receipt)
                    else:
                        self.assertEqual(
                            check_window.check(receipt),
                            {"window": receipt["window"], "preference": sign, "minimum_gap": gap},
                        )
        self.assertEqual(outcomes, {False, True})

    def test_mixed_term_and_strict_tie(self):
        mixed = _receipt(
            [75, 195, 172, 148], [34, 17, 140, 158], [55, 242, 190, 118], 2, 199, (0, 0, 2, 2)
        )
        bounds = mixed["lower_bounds"]
        self.assertGreater(min(bounds[i] for i in (0, 6, 11, 15, 18, 20)), 0)
        self.assertEqual(bounds[12], -152)
        tie = _receipt([100], [98], [102], 1, 100, (0, 0, 1, 1))
        self.assertEqual(max(tie["lower_bounds"]), 0)
        for receipt in (mixed, tie):
            with self.assertRaisesRegex(ValueError, "Strict preference"):
                check_window.check(receipt)

    def test_malformed_or_misstated(self):
        receipt = _receipt([255], [0], [255], 1, 125, (0, 0, 1, 1))
        check_window.check(receipt)
        bounds = receipt["lower_bounds"]
        for change in (
            {"schema": "inkproof.window/2"},
            {"extra": None},
            {"labels": ["A", 2]},
            {"labels": "AB"},
            {"templates": ["AA=="]},
            {"templates": ["AA==", "/x=="]},
            {"window": [13, 20, 13, 21]},
            {"box": [False, 20, 14, 21]},
            {"box": [13, 20, 526, 21]},
            {"box": [13, 20, 142, 149]},
            {"window": [13, 20, 15, 21]},
            {"paper": -1},
            {"paper": True},
            {"paper": 128},
            {"rounding": "half_even"},
            {"rounding": "floor"},
            {"preference": -1},
            {"preference": True},
            {"tolerance": 0.0},
            {"tolerance": 256},
            {"pixels": "!!!!"},
            {"pixels": "AAA="},
            {"crop_sha256": "0" * 64},
            {"witness_source_sha256": "0" * 64},
            {"witness_source_sha256": "g" * 64},
            {"lower_bounds": bounds[:-1]},
            {"lower_bounds": [float(x) for x in bounds]},
            {"lower_bounds": [bounds[0] - 1, *bounds[1:]]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_window.check(receipt | change)
        for bad in (None, [], {}, {k: v for k, v in receipt.items() if k != "paper"}):
            with self.assertRaises(ValueError):
                check_window.check(bad)

    def test_cli_with_and_without_binding(self):
        source = [119, 250, 255, 105, 239, 230]
        receipt = _receipt(source, [119, 5, 31, 105, 22, 0], source, 3, 127, (1, 0, 3, 2))
        expected = check_window.check(receipt)
        witness = {
            "schema": "inkproof.witness/1",
            "box": receipt["box"],
            "labels": receipt["labels"],
            "planes": [_encode(source), *receipt["templates"]],
            "source_sha256": receipt["witness_source_sha256"],
        }
        with tempfile.TemporaryDirectory() as folder:
            path, full = Path(folder) / "crop.json", Path(folder) / "witness.json"
            path.write_text(json.dumps(receipt), encoding="utf-8")
            full.write_text(json.dumps(witness), encoding="utf-8")
            command = [sys.executable, "-I", "-S", check_window.__file__, path]
            bound = [*command, "--witness", full]
            for args in (command, bound):
                self.assertEqual(json.loads(subprocess.check_output(args)), expected)
            for change in (
                {"box": [13.0, 20, 16, 22]},
                {"labels": ["X", "Y"]},
                {"planes": [_encode(source), *reversed(receipt["templates"])]},
                {"source_sha256": "1" * 64},
            ):
                full.write_text(json.dumps(witness | change), encoding="utf-8")
                result = subprocess.run(bound, capture_output=True, check=False)
                self.assertEqual(result.returncode, 2)
            # The crop is self-consistent but its link points to a different original.
            full.write_text(json.dumps(witness), encoding="utf-8")
            other = _receipt(
                [119, 249, 255, 105, 239, 230],
                [119, 5, 31, 105, 22, 0],
                source,
                3,
                127,
                (1, 0, 3, 2),
            )
            other["witness_source_sha256"] = witness["source_sha256"]
            check_window.check(other)
            path.write_text(json.dumps(other), encoding="utf-8")
            result = subprocess.run(bound, capture_output=True, check=False)
            self.assertIn(b"Witness crop mismatch", result.stderr)
            path.write_text('{"paper": 127, ' + json.dumps(receipt)[1:], encoding="utf-8")
            result = subprocess.run(command, capture_output=True, check=False)
            self.assertIn(b"Duplicate JSON key", result.stderr)


if __name__ == "__main__":
    unittest.main()
